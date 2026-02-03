"""Example trigger script: Automatically tag items based on content type.

This script demonstrates automatic content-based tagging.

The trigger will detect content types (URL, email, code, etc.) and
automatically tag clipboard items accordingly.
"""

from copyqng.automation import Action, ActionType, Trigger, TriggerEvent


def register(trigger_manager):
    """Register triggers with the manager."""

    def on_item_added(event_data):
        """Handle item added event."""
        item_id = event_data.get("item_id")

        if not item_id:
            return

        # Create and execute auto-tagging action
        action = Action(
            name="auto_tag",
            action_type=ActionType.AUTO_TAG,
        )

        action.execute({"item_id": item_id})

    # Create trigger
    trigger = Trigger(
        name="auto_tag_content",
        event=TriggerEvent.ITEM_ADDED,
        action=on_item_added,
        enabled=True,
    )

    # Register trigger
    trigger_manager.add_trigger(trigger)

    print("✓ Auto-tag content trigger registered")
