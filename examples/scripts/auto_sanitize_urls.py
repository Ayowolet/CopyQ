"""Example trigger script: Automatically sanitize URLs on clipboard change.

This script demonstrates how to create a custom trigger that runs when
the clipboard changes.

To use this script:
1. Copy it to ~/.config/CopyQ-NG/scripts/
2. Restart CopyQ-NG
3. The trigger will automatically load and run

The script will sanitize all URLs in clipboard items by removing tracking parameters.
"""

from copyqng.automation import Action, ActionType, Trigger, TriggerEvent


def register(trigger_manager):
    """Register triggers with the manager.

    This function is called automatically when the script is loaded.

    Args:
        trigger_manager: TriggerManager instance
    """

    def on_clipboard_change(event_data):
        """Handle clipboard change event."""
        item_id = event_data.get("item_id")

        if not item_id:
            return

        # Create and execute URL sanitization action
        action = Action(
            name="sanitize_urls",
            action_type=ActionType.SANITIZE_URL,
        )

        action.execute({"item_id": item_id})

    # Create trigger
    trigger = Trigger(
        name="auto_sanitize_urls",
        event=TriggerEvent.CLIPBOARD_CHANGE,
        action=on_clipboard_change,
        enabled=True,
    )

    # Register trigger
    trigger_manager.add_trigger(trigger)

    print("✓ Auto-sanitize URLs trigger registered")
