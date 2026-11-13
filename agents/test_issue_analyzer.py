import unittest

from pydantic import ValidationError

from agents.issue_models import IssueInput
from agents.issue_analyzer import IssueAnalyzer


class TestIssueAnalyzer(unittest.TestCase):
    """
    Automated tests for the Phase 4 Issue Understanding Agent.
    """

    def setUp(self):
        """
        Create a fresh analyzer before each test.
        """
        self.analyzer = IssueAnalyzer()

    # -----------------------------------------------------
    # TEST 1: EXTRACT ACCEPTANCE CRITERIA
    # -----------------------------------------------------

    def test_extract_acceptance_criteria(self):
        issue = IssueInput(
            title="Fix division by zero",
            description=(
                "The calculator crashes when dividing by zero.\n\n"
                "Acceptance Criteria:\n"
                "- Display an error message.\n"
                "- Keep the application running.\n\n"
                "Actual Behavior:\n"
                "- The calculator crashes."
            ),
            labels=["bug"],
        )

        result = self.analyzer.analyze(issue)

        self.assertEqual(
            result.acceptance_criteria,
            [
                "Display an error message.",
                "Keep the application running.",
            ],
        )

        print("PASS: Acceptance criteria extraction")

    # -----------------------------------------------------
    # TEST 2: IDENTIFY AFFECTED COMPONENT CATEGORIES
    # -----------------------------------------------------

    def test_identify_affected_components(self):
        issue = IssueInput(
            title="Fix login API validation",
            description=("The API accepts an invalid password."),
        )

        result = self.analyzer.analyze(issue)

        self.assertIn(
            "authentication",
            result.affected_components,
        )

        self.assertIn(
            "API",
            result.affected_components,
        )

        self.assertIn(
            "input validation",
            result.affected_components,
        )

        print("PASS: Affected component identification")

    # -----------------------------------------------------
    # TEST 3: GENERATE TEST REQUIREMENTS
    # -----------------------------------------------------

    def test_generate_test_requirements(self):
        issue = IssueInput(
            title="Fix division by zero",
            description=("The calculator crashes when dividing by zero."),
        )

        result = self.analyzer.analyze(issue)

        self.assertTrue(
            any("non-zero divisor" in test for test in result.test_requirements)
        )

        self.assertTrue(
            any("divisor is zero" in test for test in result.test_requirements)
        )

        self.assertTrue(
            any("regression test" in test for test in result.test_requirements)
        )

        print("PASS: Test requirement generation")

    # -----------------------------------------------------
    # TEST 4: DETECT A MISSING DESCRIPTION
    # -----------------------------------------------------

    def test_detect_missing_description(self):
        issue = IssueInput(
            title="Fix calculator bug",
            description="",
        )

        result = self.analyzer.analyze(issue)

        self.assertTrue(
            any(
                "no description" in ambiguity.lower()
                for ambiguity in result.ambiguities
            )
        )

        print("PASS: Missing description detection")

    # -----------------------------------------------------
    # TEST 5: ESTIMATE HIGH PRIORITY
    # -----------------------------------------------------

    def test_determine_high_priority(self):
        issue = IssueInput(
            title="Fix application crash",
            description=("The application crashes when processing a request."),
        )

        result = self.analyzer.analyze(issue)

        self.assertEqual(result.priority, "high")

        print("PASS: High priority estimation")

    # -----------------------------------------------------
    # TEST 6: RESPECT AN EXPLICIT CRITICAL LABEL
    # -----------------------------------------------------

    def test_critical_priority_label(self):
        issue = IssueInput(
            title="Investigate system failure",
            description="The system requires investigation.",
            labels=["priority: critical"],
        )

        result = self.analyzer.analyze(issue)

        self.assertEqual(result.priority, "critical")

        print("PASS: Critical priority label")

    # -----------------------------------------------------
    # TEST 7: REJECT AN EMPTY TITLE
    # -----------------------------------------------------

    def test_empty_title_is_rejected(self):
        with self.assertRaises(ValidationError):
            IssueInput(
                title="",
                description="Some issue description.",
            )

        print("PASS: Empty title validation")

    # -----------------------------------------------------
    # TEST 8: VERIFY THE OUTPUT MODEL
    # -----------------------------------------------------

    def test_analysis_returns_structured_output(self):
        issue = IssueInput(
            title="Fix calculator bug",
            description=("The calculator crashes when dividing by zero."),
            issue_number=42,
            labels=["bug"],
        )

        result = self.analyzer.analyze(issue)

        self.assertEqual(
            result.title,
            "Fix calculator bug",
        )

        self.assertEqual(
            result.issue_number,
            42,
        )

        self.assertIsInstance(
            result.problem,
            str,
        )

        self.assertIsInstance(
            result.expected_behavior,
            list,
        )

        self.assertIsInstance(
            result.acceptance_criteria,
            list,
        )

        self.assertIn(
            result.priority,
            ["low", "medium", "high", "critical"],
        )

        print("PASS: Structured analysis output")

    # -----------------------------------------------------
    # TEST 9: REJECT AN EMPTY QUERY IS NOT APPLICABLE HERE
    # -----------------------------------------------------
    # This analyzer does not take a search query.
    # Empty-query validation belongs to the Phase 3 retriever.


if __name__ == "__main__":
    unittest.main(verbosity=2)
