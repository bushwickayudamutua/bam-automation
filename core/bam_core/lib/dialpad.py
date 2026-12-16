import random
import time
from datetime import date

import requests

from bam_core.lib.airtable_v2 import Household
from bam_core.settings import DIALPAD_API_TOKEN, DIALPAD_USER_ID

DIALPAD_API_URL = "https://dialpad.com/api/v2/sms"
BAM_URL = "https://bushwickayudamutua.com/"
MAX_MESSAGE_LENGTH = 160
RANDOM_REQUEST_URL_SIZE = 4  # Size of the random hex string to append to the URL
DIALPAD_WAIT_TIME = 60 / 100  # Dialpad API limits us to 100 SMS calls per minute


class Dialpad:
    def __init__(
        self,
        api_token=DIALPAD_API_TOKEN,
        user_id=DIALPAD_USER_ID,
        logger=None,
    ):
        self.api_token = api_token
        self.user_id = user_id
        self.log = logger

    def _get_random_request_url(self):
        return BAM_URL + "".join(
            random.choices("0123456789abcdef", k=RANDOM_REQUEST_URL_SIZE)
        )

    def _clean_phone_number(self, phone_number):
        if not phone_number:
            return ""
        clean_number = "".join(filter(str.isdigit, phone_number))
        if len(clean_number) == 10:
            clean_number = "+1" + clean_number
        elif len(clean_number) == 11:
            clean_number = "+" + clean_number
        return clean_number

    def _split_message(self, message, max_length=MAX_MESSAGE_LENGTH):
        words = message.split(" ")
        split_messages = []
        current_message = ""
        for word in words:
            if len(current_message) + len(word) + 1 > max_length:
                split_messages.append(current_message.strip())
                current_message = word + " "
            else:
                current_message += word + " "
        if current_message.strip():
            split_messages.append(current_message.strip())
        return split_messages

    def send_airtable_sms(
        self, pairs: list[tuple[Household, str]], today_date: date, dry_run: bool
    ) -> None:
        num_messages_sent = 0
        for household, message in pairs:
            # Send texts via Dialpad API
            phone_number = self._clean_phone_number(household.phone_number)
            split_messages = self._split_message(message)
            sms_success = True
            for current_split_message in split_messages:
                self.log.info(
                    f"""[{phone_number}] {"WOULD SEND" if dry_run else "SENDING"}: '{current_split_message}'"""
                )

                if dry_run:
                    continue
                payload = {
                    "infer_country_code": False,
                    "to_numbers": phone_number,
                    "text": current_split_message,
                    "user_id": self.user_id,
                }
                headers = {
                    "accept": "application/json",
                    "content-type": "application/json",
                    "authorization": f"Bearer {self.api_token}",
                }
                try:
                    response = requests.post(
                        DIALPAD_API_URL, json=payload, headers=headers
                    )
                    json_resp = response.json()
                    self.log.info(f"Response: {json_resp}")
                    if not response.ok:
                        sms_success = False
                        api_error_message = json_resp.get("error", {}).get(
                            "message", "Unknown error"
                        )
                        self.log.error(
                            f"Error sending message to {phone_number}: {api_error_message}"
                        )
                        break
                except Exception:
                    sms_success = False
                    self.log.exception("Error")
                finally:
                    time.sleep(DIALPAD_WAIT_TIME)

            # Update outreach data in Airtable
            if dry_run or not sms_success:
                continue
            num_messages_sent += 1
            self.log.info(
                f"Setting 'Last Texted' for household {household.bam_id} ({household.name} at {phone_number})"
            )
            try:
                household.last_texted = today_date
                household.save()
            except Exception:
                self.log.exception(
                    f"Error setting 'Last Texted' for household {household.bam_id}"
                )

        if dry_run:
            self.log.info("Successful dry run!")
        elif (num_failed := len(pairs) - num_messages_sent) > 0:
            self.log.info(f"{num_failed} messages failed!")
