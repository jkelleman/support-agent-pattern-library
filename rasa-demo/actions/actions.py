"""Custom actions for the support pattern bot.

Each action names the pattern from ../patterns/ that it puts into practice.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Text

from rasa_sdk import Action, FormValidationAction, Tracker
from rasa_sdk.events import ActionExecuted, ActiveLoop, SessionStarted, SlotSet
from rasa_sdk.executor import CollectingDispatcher

from . import mock_services as svc

DEVICE_LABELS = {
    "roku": "Roku",
    "tv": "TV",
    "phone": "phone",
    "computer": "computer",
    "game console": "game console",
}

CLARIFY_BUTTONS = [
    {"title": "A show won't play or keeps stopping", "payload": "/playback_problem"},
    {"title": "I can't sign in", "payload": "/sign_in_problem"},
    {"title": "Something else", "payload": "/something_else"},
]


def device_label(tracker: Tracker) -> Optional[str]:
    device = tracker.get_slot("device")
    if not device:
        return None
    return DEVICE_LABELS.get(str(device).lower(), str(device))


def plan_change_quote() -> tuple[str, List[Dict[Text, Any]]]:
    """confirm-before-action: exact values from the plan service, the one
    consequence most likely to be missed, then a yes/no question."""
    new_plan = "Standard with ads"
    plan = svc.PLANS[new_plan]
    text = (
        f"Here's the change: you'll move from {svc.ACCOUNT['plan']} to {new_plan}, "
        f"starting on your next billing date, {svc.ACCOUNT['next_billing_date']}. "
        f"Your price drops to {plan['price']} a month. Downloads will be limited "
        f"to {plan['download_limit']} titles. Want me to make the change?"
    )
    events = [
        SlotSet("pending_action", "change_plan"),
        SlotSet("issue", "plan_change"),
        SlotSet("hedge_count", 0),
    ]
    return text, events


def cancel_confirmation() -> tuple[str, List[Dict[Text, Any]]]:
    text = (
        f"OK. Your membership will end on {svc.ACCOUNT['next_billing_date']}, and you "
        f"can keep watching until then. If you come back within "
        f"{svc.ACCOUNT['rejoin_window']}, your profiles and My List will still be "
        f"here. Should I cancel now?"
    )
    return text, [SlotSet("pending_action", "cancel"), SlotSet("hedge_count", 0)]


SENSITIVE_INTENTS = {"inform_code"}
DIGITS = re.compile(r"\d{4,}")


def last_user_message(tracker: Tracker, skip_latest: bool = True) -> str:
    """The member's last words for the handoff summary. Verification codes
    and other long numbers never leave the bot (verify-before-sensitive-info)."""
    texts = []
    for e in tracker.events:
        if e.get("event") != "user" or not e.get("text") or e["text"].startswith("/"):
            continue
        intent = (e.get("parse_data") or {}).get("intent", {}).get("name")
        if intent in SENSITIVE_INTENTS:
            continue
        texts.append(DIGITS.sub("[redacted]", e["text"]))
    if skip_latest and len(texts) > 1:
        return texts[-2]
    return texts[-1] if texts else ""


def handoff(dispatcher: CollectingDispatcher, tracker: Tracker) -> List[Dict[Text, Any]]:
    """escalate-to-human + warm-handoff: say who, how long and what is passed
    along, then send the human agent a structured summary."""
    issue = tracker.get_slot("issue") or "other"
    team, wait = {
        "billing": ("our account team", svc.HANDOFF_WAIT_MINUTES["account"]),
        "plan_change": ("our billing team", svc.HANDOFF_WAIT_MINUTES["billing"]),
        "cancellation": ("our billing team", svc.HANDOFF_WAIT_MINUTES["billing"]),
    }.get(issue, ("a support agent", svc.HANDOFF_WAIT_MINUTES["support"]))

    device = device_label(tracker)
    steps = tracker.get_slot("steps_tried") or []
    facts = {
        "playback": "that the show won't play" + (f" on your {device}" if device else ""),
        "sign_in": "that you can't sign in",
        "plan_change": "that you asked about changing your plan",
        "cancellation": "that you asked to cancel",
        "billing": "that you asked about your billing details",
    }.get(issue)
    if facts and steps:
        facts += " and that you've already " + " and ".join(steps)
    passing = (
        f"I'll pass along {facts}, so you won't have to repeat it."
        if facts
        else "I'll pass along what you've told me, so you won't have to repeat it."
    )
    dispatcher.utter_message(
        text=f"Sure. I'm connecting you with {team} now. The wait is about {wait} minutes. {passing}"
    )

    attempts = int((tracker.get_slot("clarify_count") or 0) + (tracker.get_slot("correction_count") or 0))
    last = last_user_message(tracker)
    frustrated = attempts > 0 or bool(re.search(r"[A-Z]{3,}|!!|useless", last))
    summary = {
        "intent": issue,
        "device": device,
        "steps_tried": steps,
        "agent_attempts": attempts,
        "sentiment": "frustrated" if frustrated else "neutral",
        "risk_flags": ["unverified"] if issue == "billing" and not tracker.get_slot("verified") else [],
        "verbatim_last_message": last,
    }
    dispatcher.utter_message(json_message={"handoff_summary": summary})
    # A transfer ends automated collection: close any open form.
    return [
        SlotSet("pending_action", None),
        SlotSet("hedge_count", 0),
        ActiveLoop(None),
        SlotSet("requested_slot", None),
    ]


CLEAR_PENDING = [SlotSet("pending_action", None), SlotSet("hedge_count", 0)]


class ActionClarify(Action):
    """clarify-ambiguous-intent: 2-3 options in the member's words plus an
    open option. Never ask a third time; hand off instead."""

    def name(self) -> Text:
        return "action_clarify"

    def run(self, dispatcher, tracker, domain):
        count = int(tracker.get_slot("clarify_count") or 0) + 1
        if count >= 3:
            events = handoff(dispatcher, tracker)
            return [SlotSet("clarify_count", count)] + events
        text = (
            "Sorry about that. Which of these is closest?"
            if count == 1
            else "Let me try once more. Which of these is closest? You can also tell me in a few words."
        )
        dispatcher.utter_message(text=text, buttons=CLARIFY_BUTTONS)
        return [SlotSet("clarify_count", count)] + CLEAR_PENDING


class ActionCheckKnownIssue(Action):
    """proactive-known-issue: lead with an outage before any troubleshooting."""

    def name(self) -> Text:
        return "action_check_known_issue"

    def run(self, dispatcher, tracker, domain):
        events = [SlotSet("issue", "playback"), SlotSet("clarify_count", 0)] + CLEAR_PENDING
        message = svc.known_issue(tracker.latest_message.get("text") or "")
        if message:
            dispatcher.utter_message(text=message)
            return events + [SlotSet("known_issue", True)]
        return events + [SlotSet("known_issue", False)]


class ActionTroubleshootStep(Action):
    """context-carryover: uses the device the member already named and skips
    any step they've already tried."""

    def name(self) -> Text:
        return "action_troubleshoot_step"

    def run(self, dispatcher, tracker, domain):
        device = device_label(tracker) or "device"
        steps = list(tracker.get_slot("steps_tried") or [])
        just_recovered = tracker.latest_message.get("intent", {}).get("name") == "correction"
        lead = "" if just_recovered else f"Got it, your {device}. "
        if "restarted the app" in steps:
            opener = "Let's check your connection next." if just_recovered else (
                f"{lead}Since you've already restarted the app, let's check your connection."
            )
            text = (
                f"{opener} "
                f"On your {device}, open Settings > Network and run the connection check. "
                "Does it say you're connected?"
            )
        else:
            text = f"{lead}Let's check one thing first: does a different show play?"
        dispatcher.utter_message(text=text)
        return [SlotSet("issue", "playback"), SlotSet("steps_tried", steps)] + CLEAR_PENDING


class ActionRecover(Action):
    """recover-from-misunderstanding: own it once, restate in the member's
    words, keep what they said, continue. Offer a human on the second miss."""

    def name(self) -> Text:
        return "action_recover"

    def run(self, dispatcher, tracker, domain):
        count = int(tracker.get_slot("correction_count") or 0) + 1
        text = (tracker.latest_message.get("text") or "").lower()
        events: List[Dict[Text, Any]] = [SlotSet("correction_count", count)] + CLEAR_PENDING

        if "already" in text and "restart" in text:
            steps = list(tracker.get_slot("steps_tried") or [])
            if "restarted the app" not in steps:
                steps.append("restarted the app")
            events.append(SlotSet("steps_tried", steps))

        if count >= 2:
            dispatcher.utter_message(
                text=(
                    "Sorry, I got that wrong again. Want me to connect you with a person? "
                    "I'll pass along what you've told me, so you won't have to repeat it."
                )
            )
            return events + [SlotSet("pending_action", "handoff"), SlotSet("recovery", "offer_human")]

        device = device_label(tracker)
        steps_now = next(
            (e["value"] for e in reversed(events) if e.get("name") == "steps_tried"),
            tracker.get_slot("steps_tried") or [],
        )
        is_playback = bool(re.search(r"\b(play|load|buffer|stream|video|show|stopping)", text))
        mentions_sign_in = bool(re.search(r"sign in|log ?in|password", text))
        if is_playback or (tracker.get_slot("issue") == "playback" and not mentions_sign_in):
            where = f" on your {device}" if device else ""
            if "can sign" in text or "can log" in text:
                restated = f"You're signed in, but the show won't play{where}."
            elif steps_now:
                restated = f"The show still won't play{where}, even after that."
            else:
                restated = f"The show won't play{where}."
            dispatcher.utter_message(text=f"My mistake. {restated}")
            return events + [SlotSet("issue", "playback"), SlotSet("recovery", "playback")]
        if mentions_sign_in and "can sign" not in text:
            dispatcher.utter_message(text="My mistake. You can't sign in.")
            return events + [SlotSet("issue", "sign_in"), SlotSet("recovery", "sign_in")]
        dispatcher.utter_message(
            text="My mistake. Tell me in a few words what you're seeing, and I'll pick it up from there."
        )
        return events + [SlotSet("recovery", "unclear")]


class ActionSignInHelp(Action):
    def name(self) -> Text:
        return "action_sign_in_help"

    def run(self, dispatcher, tracker, domain):
        dispatcher.utter_message(response="utter_sign_in_help")
        return [
            SlotSet("issue", "sign_in"),
            SlotSet("pending_action", "send_sign_in_link"),
            SlotSet("clarify_count", 0),
        ]


class ActionQuotePlanChange(Action):
    def name(self) -> Text:
        return "action_quote_plan_change"

    def run(self, dispatcher, tracker, domain):
        text, events = plan_change_quote()
        dispatcher.utter_message(text=text)
        return events


class ActionStartCancel(Action):
    """respectful-cancellation: one offer, only when it fixes the stated
    reason, then straight to a clear confirmation."""

    def name(self) -> Text:
        return "action_start_cancel"

    def run(self, dispatcher, tracker, domain):
        events: List[Dict[Text, Any]] = [SlotSet("issue", "cancellation")]
        reason = tracker.get_slot("cancel_reason")
        offer = svc.OFFERS.get(reason or "")
        if offer and not tracker.get_slot("offer_made"):
            dispatcher.utter_message(
                text=(
                    f"I can help with that. One option first: the plan with ads is "
                    f"{offer['price']} a month and keeps most of what you watch. Want to "
                    f"switch to that, or go ahead and cancel?"
                )
            )
            return events + [
                SlotSet("offer_made", True),
                SlotSet("pending_action", "switch_to_ads"),
                SlotSet("hedge_count", 0),
            ]
        text, more = cancel_confirmation()
        dispatcher.utter_message(text=text)
        return events + more


class ActionResolvePending(Action):
    """A clear yes runs only the action that was named and confirmed."""

    def name(self) -> Text:
        return "action_resolve_pending"

    def run(self, dispatcher, tracker, domain):
        pending = tracker.get_slot("pending_action")
        done = [SlotSet("pending_action", None), SlotSet("hedge_count", 0)]
        acct = svc.ACCOUNT
        if pending == "change_plan":
            dispatcher.utter_message(
                text=(
                    f"Done. Your plan changes on {acct['next_billing_date']}. Until then, "
                    "nothing changes. You can switch back anytime in Account > Plan."
                )
            )
            return done
        if pending == "switch_to_ads":
            text, events = plan_change_quote()
            dispatcher.utter_message(text=text)
            return events
        if pending == "cancel":
            dispatcher.utter_message(
                text=(
                    f"Done. Your membership ends on {acct['next_billing_date']}, and you can "
                    "keep watching until then. To come back, sign in and pick a plan."
                )
            )
            return done
        if pending == "send_sign_in_link":
            dispatcher.utter_message(
                text="Sent. Check the email on file for a sign-in link. It works for 15 minutes."
            )
            return done
        if pending == "handoff":
            return handoff(dispatcher, tracker)
        dispatcher.utter_message(text="Great. What else can I help with?")
        return done


class ActionDeclinePending(Action):
    """The "no" path is as easy as the "yes" path."""

    def name(self) -> Text:
        return "action_decline_pending"

    def run(self, dispatcher, tracker, domain):
        pending = tracker.get_slot("pending_action")
        done = [SlotSet("pending_action", None), SlotSet("hedge_count", 0)]
        if pending == "switch_to_ads":
            text, events = cancel_confirmation()
            dispatcher.utter_message(text=text)
            return events
        messages = {
            "change_plan": f"OK, I won't change anything. You're still on {svc.ACCOUNT['plan']}.",
            "cancel": "OK, your membership stays as it is. Nothing has changed.",
            "send_sign_in_link": "OK. You can reset your password anytime from the sign-in screen.",
            "handoff": "OK. I'm here if you want to keep going. What would you like to try next?",
        }
        dispatcher.utter_message(text=messages.get(pending, "OK. What can I help with?"))
        return done


class ActionRestatePending(Action):
    """confirm-before-action: a hedged reply is never a yes. Restate once;
    a second hedge counts as no."""

    def name(self) -> Text:
        return "action_restate_pending"

    def run(self, dispatcher, tracker, domain):
        pending = tracker.get_slot("pending_action")
        count = int(tracker.get_slot("hedge_count") or 0) + 1
        if pending == "switch_to_ads":
            if count >= 2:
                text, events = cancel_confirmation()
                dispatcher.utter_message(text=text)
                return events
            dispatcher.utter_message(
                text="No problem. Would you like the plan with ads, or should I go ahead with cancelling?"
            )
            return [SlotSet("hedge_count", count)]
        if pending in ("change_plan", "cancel") and count >= 2:
            dispatcher.utter_message(
                text="No problem. I'll leave everything as it is for now. You can come back to this anytime."
            )
            return [SlotSet("pending_action", None), SlotSet("hedge_count", 0)]
        if pending == "change_plan":
            plan = svc.PLANS["Standard with ads"]
            dispatcher.utter_message(
                text=(
                    f"No problem. In short: {plan['price']} a month instead of "
                    f"{svc.ACCOUNT['price']}, with ads and a {plan['download_limit']}-title "
                    f"download limit, starting {svc.ACCOUNT['next_billing_date']}. I'll only "
                    "change it if you say yes. Want me to go ahead?"
                )
            )
        elif pending == "cancel":
            dispatcher.utter_message(
                text=(
                    f"No problem. In short: your membership would end on "
                    f"{svc.ACCOUNT['next_billing_date']}. I'll only cancel if you say yes. "
                    "Want me to go ahead?"
                )
            )
        elif pending:
            dispatcher.utter_message(text="No problem. Just say yes or no.")
        else:
            dispatcher.utter_message(text="No problem. What can I help with?")
        return [SlotSet("hedge_count", count)]


class ValidateVerifyForm(FormValidationAction):
    """verify-before-sensitive-info: accept the code either way so the form
    ends, and never say which part failed."""

    def name(self) -> Text:
        return "validate_verify_form"

    def validate_verification_code(self, slot_value, dispatcher, tracker, domain):
        ok = str(slot_value).strip() == svc.VERIFICATION_CODE
        return {"verification_code": "received", "verified": ok}


class ActionShowBilling(Action):
    def name(self) -> Text:
        return "action_show_billing"

    def run(self, dispatcher, tracker, domain):
        events = [SlotSet("issue", "billing"), SlotSet("verification_code", None)] + CLEAR_PENDING
        if tracker.get_slot("verified"):
            acct = svc.ACCOUNT
            dispatcher.utter_message(
                text=(
                    f"Thanks, you're verified. Your last charge was {acct['last_charge']}, "
                    f"to {acct['payment_method']}. Your next bill is on {acct['next_billing_date']}."
                )
            )
            return events
        dispatcher.utter_message(
            text=(
                "That code didn't work, so I can't share billing details yet. You can get "
                "back into your account at help.example.com/recover, or I can connect you "
                "with our account team. Want me to connect you?"
            )
        )
        return events + [SlotSet("pending_action", "handoff")]


class ActionHandoff(Action):
    def name(self) -> Text:
        return "action_handoff"

    def run(self, dispatcher, tracker, domain):
        return handoff(dispatcher, tracker)


class ActionNoAnswer(Action):
    """graceful-no-answer: say so plainly, don't guess, give the next step."""

    def name(self) -> Text:
        return "action_no_answer"

    def run(self, dispatcher, tracker, domain):
        dispatcher.utter_message(
            text=(
                "I don't have that information, so I won't guess. The Help Center at "
                "help.example.com is the best place to check, or I can connect you with "
                "a person. Want me to connect you?"
            )
        )
        return [SlotSet("pending_action", "handoff"), SlotSet("issue", "other"), SlotSet("hedge_count", 0)]


class ActionSessionStart(Action):
    """context-carryover across sessions keeps what the member told us, but a
    confirmation never outlives the session it was asked in."""

    def name(self) -> Text:
        return "action_session_start"

    def run(self, dispatcher, tracker, domain):
        events: List[Dict[Text, Any]] = [SessionStarted()]
        keep = {"device", "issue", "steps_tried"}
        for name, value in tracker.current_slot_values().items():
            if name in keep and value is not None:
                events.append(SlotSet(name, value))
        events.append(ActionExecuted("action_listen"))
        return events
