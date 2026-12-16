from bam_core.functions.base import Function
from bam_core.functions.params import Param, Params
from bam_core.lib.airtable_v2 import Household
from bam_core.utils.etc import get_first_word, now_est
from datetime import date


class SendDialpadSMSV2(Function):
    """
    Given an Airtable view, send SMS messages to phone numbers in the view via Dialpad.
    """

    params = Params(
        Param(
            name="view_name",
            type="string",
            required=True,
            description="An Airtable view name to fetch Household records from.",
        ),
        Param(
            name="message_template",
            type="string",
            required=True,
            description="The template of the message to send via SMS. Use [FIRST_NAME] to insert the first name and [REQUEST_URL] to insert a request form URL which is randomized so it wont get blocked by Dialpad.",
        ),
        Param(
            name="exclude_texted_today",
            type="bool",
            default=True,
            description="If true, households that were texted today will be excluded.",
        ),
        Param(
            name="max_messages",
            type="int",
            default=None,
            description="The maximum number of messages to send. If not specified, all records across all the views will be processed.",
            required=False,
        ),
        Param(
            name="dry_run",
            type="bool",
            default=True,
            description="If true, messages will not be sent and only logged. Useful for testing.",
        ),
    )

    def run(self, params):
        """
        Snapshot Airtable tables
        """
        view_name = params.get("view_name")
        message_template = params.get("message_template")
        exclude_texted_today = params.get("exclude_texted_today", True)
        max_messages = params.get("max_messages", 500)
        dry_run = params.get("dry_run", True)

        # Pull records from the Households view (and exclude last texted today by default):
        today_date = now_est().date()
        households_formula = Household.last_texted.ne(today_date) if exclude_texted_today else None
        households_all = Household.all(view=view_name, formula=households_formula, max_records=max_messages)

        self.log.info(f"Selected {len(households_all)} households!")

        pairs = []
        for household in households_all:
            request_url = self.dialpad._get_random_request_url()
            first_name = get_first_word(household.name)
            message = message_template.replace("[FIRST_NAME]", first_name).replace(
                "[REQUEST_URL]", request_url
            )
            pairs.append((household, message))

        self.dialpad.send_airtable_sms(
            pairs=pairs,
            today_date=today_date,
            dry_run=dry_run,
        )


if __name__ == "__main__":
    SendDialpadSMSV2().run_cli()
