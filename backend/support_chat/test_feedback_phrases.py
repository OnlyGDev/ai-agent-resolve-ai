from django.test import SimpleTestCase

from support_chat.feedback import confirms_resolution, normalize


class ResolutionPhraseTests(SimpleTestCase):
    def test_clear_positive_variations(self):
        for text in ("Okay, it’s working.", "Yes, it’s working now!", "Yep, that worked.",
                     "Perfect, that fixed it.", "All good now, thank you.", "The issue is solved"):
            with self.subTest(text=text):
                self.assertTrue(confirms_resolution(normalize(text)))

    def test_short_yes_needs_an_immediate_fix_question(self):
        for text in ("Yes", "Yes, it’s good.", "It’s good", "Yeah, it’s good"):
            with self.subTest(text=text):
                self.assertTrue(confirms_resolution(normalize(text), "Did that fix it?"))
                self.assertFalse(confirms_resolution(normalize(text), "Would you like me to draft a support ticket?"))
                self.assertFalse(confirms_resolution(normalize(text)))

    def test_negation_unrelated_intent_and_followup_never_close(self):
        for text in ("It is not working now", "Yes, create a ticket.", "Okay but it’s still blank",
                     "No, that didn’t work.", "Yes, but the cart still isn’t updating."):
            with self.subTest(text=text):
                self.assertFalse(confirms_resolution(normalize(text), "Is it working now?"))
