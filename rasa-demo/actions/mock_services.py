"""Mock account, plan, status and verification services for the demo.

The patterns say prices, dates and offers must come from a source system,
never from the model (confirm-before-action, respectful-cancellation). These
stand-ins play that role. All values are illustrative.
"""
from __future__ import annotations

import os

ACCOUNT = {
    "plan": "Standard",
    "price": "$17.99",
    "next_billing_date": "March 14",
    "last_charge": "$17.99 on February 14",
    "payment_method": "the Visa ending in 4417",
    "rejoin_window": "10 months",
}

PLANS = {
    "Standard with ads": {"price": "$7.99", "download_limit": 15},
}

# Offers tool: only reasons listed here have a direct fix.
OFFERS = {
    "price": {"plan": "Standard with ads", "price": "$7.99"},
}

HANDOFF_WAIT_MINUTES = {"support": 4, "billing": 3, "account": 6}

# A code "sent" to the email on file. In a real system this is one-time and
# never shown to the model.
VERIFICATION_CODE = "482913"


def known_issue(member_text: str = "") -> str | None:
    """Return a member-facing outage message when an active incident matches
    what the member described. Other playback problems go to troubleshooting.

    Set DEMO_KNOWN_ISSUE=1 to simulate a live event outage.
    """
    affected = "live" in member_text.lower()
    if os.environ.get("DEMO_KNOWN_ISSUE") == "1" and affected:
        return (
            "We're seeing a problem right now that's causing the live event to "
            "buffer for some members in the US. Our team is working on it. You "
            "don't need to restart anything. If it's still happening in 15 "
            "minutes, or if your problem is different, let me know."
        )
    return None
