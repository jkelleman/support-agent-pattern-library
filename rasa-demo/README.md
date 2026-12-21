<p align="center"><picture><source media="(prefers-reduced-motion: reduce)" srcset="assets/confirm.png"><img src="assets/confirm.gif" alt="A chat with the Rasa support bot. The member asks for a cheaper plan. The bot names the plan, price, date and download limit, then asks for a yes. The member says “ok I guess,” so the bot restates the change once. The member says yes and the bot confirms the change." width="100%"></picture></p>

# The pattern library, running on Rasa

[![Rasa Open Source 3.6](https://img.shields.io/badge/Rasa%20Open%20Source-3.6-2347e8)](https://rasa.com/docs/rasa/)
[![Tests: 8 of 8 conversations](https://img.shields.io/badge/end--to--end%20tests-8%2F8%20pass-ffe066)](tests/test_stories.yml)
[![Python 3.10](https://img.shields.io/badge/python-3.10-2347e8?logo=python&logoColor=white)](https://www.python.org/)

**The ten conversation patterns in this repo, built and tested as a working support assistant.**

The parent library says how a support agent should clarify, confirm, recover and hand off. This folder shows the same patterns working in a real framework, with intents, slots, forms, rules and custom actions, and with a test conversation for each one.

All account values, prices, dates and outages are sample data, served by [`actions/mock_services.py`](actions/mock_services.py).

## Why Rasa

- **The patterns map 1:1 to Rasa's parts.** Intents, sample utterances, slots, forms, rules and fallbacks are the same building blocks the patterns describe, so nothing had to be bent to fit.
- **High-risk turns stay predictable.** Rules handle confirmation, verification and cancellation, so the bot can't improvise a price or skip a yes. A learned policy (TED) handles the looser turns.
- **Values come from a source system.** The patterns say prices, dates and offers must never come from the model. Custom actions read them from a service, so every number in a reply is grounded.
- **Everything is testable.** `rasa test` runs whole conversations and checks what the bot understood and what it did next. Each pattern gets one.
- **It's open source and runs offline.** No API keys and no cloud account, so anyone can clone it and run the tests.
- **The skills carry over.** Intents, slots, utterances and fallback intents work the same way in Amazon Lex and Dialogflow, so the design choices here transfer.

## How a message moves through the bot

<p align="center"><picture><source media="(prefers-reduced-motion: reduce)" srcset="assets/pipeline.png"><img src="assets/pipeline.gif" alt="Animation of one message moving through six steps: the member's message, NLU finding the intent and the device, a confidence check, rules and policy, a custom action, and the reply. The member named the TV once, so the bot never asks for it." width="100%"></picture></p>

1. **NLU (DIET classifier)** reads the message, picks an intent and pulls out entities such as the device.
2. **A confidence check** (`FallbackClassifier`) turns a low-confidence or near-tie guess into a clarifying question, never a wrong answer.
3. **Rules and the TED policy** choose the next step from the conversation so far.
4. **Custom actions** fill in exact values from the mock services and keep track of what the member already said.

## How each pattern was built

| Pattern | What the bot does | Rasa parts |
| --- | --- | --- |
| [Clarify an ambiguous intent](../patterns/clarify-ambiguous-intent.md) | Offers 3 options in the member's words plus "something else." After two tries, hands off. | `vague_problem` intent, `FallbackClassifier`, `action_clarify` with buttons |
| [Carry context forward](../patterns/context-carryover.md) | Never asks for a device the member already named. | `device` slot filled from any message, `troubleshoot_form` skips filled slots |
| [Lead with a known issue](../patterns/proactive-known-issue.md) | Checks for an outage before any troubleshooting. | `action_check_known_issue`, rules branch on `known_issue` |
| [Confirm before acting](../patterns/confirm-before-action.md) | Names the plan, price, date and the one catch, then waits for a clear yes. | `action_quote_plan_change`, `hedge` intent, `action_restate_pending` |
| [Verify before sharing](../patterns/verify-before-sensitive-info.md) | Sends a code first and never says which part failed. | `verify_form`, regex `code` entity, `validate_verify_form` |
| [Respectful cancellation](../patterns/respectful-cancellation.md) | Makes one offer, only when it fixes the stated reason. | `cancel_reason` entity, `offer_made` slot, `action_start_cancel` |
| [Recover from a mistake](../patterns/recover-from-misunderstanding.md) | Owns it in one phrase and keeps what the member said. Offers a person on the second miss. | `correction` intent, `recovery` slot, `action_recover` |
| [Say "I don't know"](../patterns/graceful-no-answer.md) | Says it doesn't know, doesn't guess, and offers the next step. | `out_of_scope` intent, `action_no_answer` |
| [Decide when to escalate](../patterns/escalate-to-human.md) | Transfers right away when asked. | `request_human` intent, rule to `action_handoff` |
| [Warm handoff](../patterns/warm-handoff.md) | Tells the member who, how long and what's passed along, and sends the agent a structured summary. | `action_handoff`, JSON summary message |

## What I did for the member's experience

- **A hedge is its own intent.** "ok I guess," "hmm" and "I'm not sure" train a `hedge` intent, so they can never be read as a yes. The bot restates once; a second hedge counts as no.
- **One offer, then out.** A cancellation gets at most one offer, and only when it fixes the reason the member gave. No guilt, no maze.
- **No question asked twice.** The device slot fills from any message, and the form skips any slot that's already filled.
- **Recovery keeps the details.** After a correction, the bot keeps the device and the steps already tried, and moves to the next step.
- **The exit stays visible.** The bot never asks a clarifying question a third time, offers a person after a second miss, and transfers at once when asked.
- **Security without blame.** A wrong code gets the same message whatever went wrong, plus a recovery path. The bot never asks for a password or card number.
- **The human agent starts warm.** The handoff sends intent, device, steps tried, attempts, sentiment, risk flags and the member's last words.
- **The "no" path is as easy as "yes."** Every confirmation has a plain decline that changes nothing and says so.

<p align="center"><picture><source media="(prefers-reduced-motion: reduce)" srcset="assets/recover.png"><img src="assets/recover.gif" alt="A chat where the bot misreads the member twice. It owns the first miss and keeps the Roku and the app restart. On the second miss it offers a person, then hands off with a summary so the member doesn't repeat anything." width="100%"></picture></p>

## What worked

<p align="center"><picture><source media="(prefers-reduced-motion: reduce)" srcset="assets/results.png"><img src="assets/results.gif" alt="Ten patterns get checked off one by one, and two counters fill: 8 of 8 test conversations pass and 38 of 38 bot actions are correct." width="100%"></picture></p>

- **8 of 8 end-to-end test conversations pass, with 38 of 38 bot actions correct** ([`tests/test_stories.yml`](tests/test_stories.yml)).
- **More real phrasings made the biggest difference.** Doubling the training examples, in the way members actually talk, raised held-out intent accuracy from 56% to 70% (3-fold cross-validation). That's a solid start for a small set, and the clarify fallback catches the misses instead of guessing.
- **Reading the transcripts changed the design.** The first run said "Got it, your Roku" right after "My mistake… on your Roku," and repeated a step the member had already tried. I cut the echo after a correction and made the next step depend on what the member already did.
- **Rules plus a policy was the right split.** Rules made the risky turns predictable. The policy handled the loose ones without a rule for every path.

Full sample conversations, one per pattern, are in [`transcripts/transcripts.json`](transcripts/transcripts.json).

## Limits and next steps

- **Small training set.** Each intent has about 10 to 20 examples. Real member messages would come next, and the clarify fallback is the safety net until then.
- **Mock services.** Account, plan, offers and status are sample data. Swapping in real APIs changes only `actions/mock_services.py`.
- **Chat only.** The patterns include voice variants; a voice channel would use two options in place of three.
- **An LLM-based version.** Rasa Pro's CALM flows would keep the same rules and let a language model handle understanding. That's the next build.

## Run it yourself

```bash
cd rasa-demo
python3.10 -m venv .venv && source .venv/bin/activate
pip install rasa==3.6.21

rasa train
rasa run actions &                         # custom actions on port 5055
rasa test --stories tests/test_stories.yml # end-to-end tests
rasa shell                                 # chat with it

# Capture the sample transcripts
rasa run --enable-api --credentials credentials.yml &
python scripts/capture_transcripts.py scripts/conversations.json transcripts/transcripts.json

# Simulate a live event outage for the known-issue pattern
DEMO_KNOWN_ISSUE=1 rasa run actions &
```

## Files

```
credentials.yml          REST channel for the transcript script
config.yml               NLU pipeline (DIET, fallback) and policies (rules, memoization, TED)
domain.yml               intents, entities, slots, forms, responses and actions
data/nlu.yml             training examples in members' own words
data/rules.yml           predictable turns, one block per pattern
data/stories.yml         sample multi-turn paths for the policy
actions/actions.py       custom actions, each named for its pattern
actions/mock_services.py sample account, plan, offer, status and verification data
tests/test_stories.yml   one end-to-end test conversation per pattern
scripts/                 replays the sample conversations against a running bot
transcripts/             sample conversations captured from the running bot
assets/                  README animations
```

Built by [Jen Kelleman](https://aiwithjen.com) · [Pattern library](../README.md)
