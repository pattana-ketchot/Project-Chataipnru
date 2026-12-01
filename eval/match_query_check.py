"""Regression checks; run with backend dependencies and PYTHONPATH=backend."""
import unittest

from app.services.program_match import build_match_query, build_profile_text


class MatchQueryChecks(unittest.TestCase):
    def test_request_wrapper_does_not_change_interest_vector(self):
        for prefix in ("สาขาไหนเหมาะกับคน", "หลักสูตรใดเหมาะกับผู้ที่"):
            answers = {"extra": prefix + "ชอบทำงานกับคอมพิวเตอร์"}
            self.assertEqual(build_match_query(answers), "ชอบทำงานกับคอมพิวเตอร์")
            self.assertEqual(build_profile_text(answers), answers["extra"])

    def test_plain_interest_and_career_are_preserved(self):
        answers = {"extra": "ชอบเขียนโปรแกรม", "career_goal": ["นักพัฒนาเว็บไซต์"]}
        self.assertEqual(
            build_match_query(answers),
            "ชอบเขียนโปรแกรม เป้าหมายอาชีพคือ นักพัฒนาเว็บไซต์",
        )

    def test_empty_interest_does_not_create_empty_query(self):
        text = "สาขาไหนเหมาะกับคน"
        self.assertEqual(build_match_query({"extra": text}), text)


if __name__ == "__main__":
    unittest.main()
