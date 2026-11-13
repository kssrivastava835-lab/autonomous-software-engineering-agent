import re

from agents.issue_models import IssueInput, IssueAnalysis


# =========================================================
# PHASE 4: ISSUE UNDERSTANDING AGENT
# =========================================================


class IssueAnalyzer:
    """
    Analyzes software engineering issues and converts them
    into structured requirements.
    """

    # -----------------------------------------------------
    # INITIALIZATION
    # -----------------------------------------------------

    def __init__(self):
        self.name = "Issue Understanding Agent"

    # -----------------------------------------------------
    # NORMALIZE TEXT
    # -----------------------------------------------------

    @staticmethod
    def _normalize_text(text: str) -> str:
        """
        Normalize whitespace without changing the meaning.
        """

        return re.sub(r"\s+", " ", text).strip()

    # -----------------------------------------------------
    # EXTRACT BULLET POINTS
    # -----------------------------------------------------

    @staticmethod
    def _extract_bullet_points(text: str) -> list[str]:
        """
        Extract simple Markdown bullet points and numbered
        list items.
        """

        results = []

        for line in text.splitlines():

            line = line.strip()

            match = re.match(
                r"^(?:[-*+]|\d+[.)])\s+(.+)$",
                line,
            )

            if match:
                item = match.group(1).strip()

                if item:
                    results.append(item)

        return results

    # -----------------------------------------------------
    # EXTRACT REQUIREMENTS
    # -----------------------------------------------------

    def _extract_requirements(
        self,
        description: str,
    ) -> list[str]:
        """
        Extract explicitly listed requirements.

        The rules look for common requirement sections.
        """

        lines = description.splitlines()

        requirements = []

        collecting = False

        requirement_headers = {
            "acceptance criteria",
            "expected behavior",
            "expected behaviour",
            "requirements",
            "what should happen",
        }

        stop_headers = {
            "actual behavior",
            "actual behaviour",
            "steps to reproduce",
            "current behavior",
            "current behaviour",
            "additional context",
            "notes",
        }

        for line in lines:

            stripped = line.strip()

            normalized_header = stripped.lower().strip(
                "# :*"
            )

            if normalized_header in requirement_headers:
                collecting = True
                continue

            if normalized_header in stop_headers:
                collecting = False
                continue

            if not stripped:
                continue

            if collecting:

                bullet = re.match(
                    r"^(?:[-*+]|\d+[.)])\s+(.+)$",
                    stripped,
                )

                if bullet:
                    requirements.append(
                        bullet.group(1).strip()
                    )

        return requirements

    # -----------------------------------------------------
    # IDENTIFY POTENTIALLY AFFECTED COMPONENTS
    # -----------------------------------------------------

    @staticmethod
    def _identify_components(
        title: str,
        description: str,
    ) -> list[str]:
        """
        Identify possible components mentioned in the issue.

        These are keyword-based candidates, not verified
        repository locations.
        """

        text = f"{title}\n{description}".lower()

        component_rules = {
            "authentication": [
                "login",
                "authentication",
                "authenticate",
                "password",
                "sign in",
            ],
            "authorization": [
                "permission",
                "authorization",
                "access control",
                "forbidden",
            ],
            "database": [
                "database",
                "sql",
                "query",
                "database connection",
            ],
            "API": [
                "api",
                "endpoint",
                "http request",
                "response status",
            ],
            "input validation": [
                "validation",
                "invalid input",
                "validate input",
                "input check",
            ],
            "error handling": [
                "exception",
                "error handling",
                "crash",
                "division by zero",
                "zero divisor",
            ],
            "testing": [
                "unit test",
                "integration test",
                "test case",
                "pytest",
                "tests",
            ],
            "performance": [
                "slow",
                "performance",
                "latency",
                "memory usage",
                "timeout",
            ],
            "user interface": [
                "ui",
                "user interface",
                "button",
                "frontend",
                "display",
            ],
        }

        components = []

        for component, keywords in component_rules.items():

            if any(
                keyword in text
                for keyword in keywords
            ):
                components.append(component)

        return components

    # -----------------------------------------------------
    # GENERATE TEST REQUIREMENTS
    # -----------------------------------------------------

    @staticmethod
    def _generate_test_requirements(
        title: str,
        description: str,
        requirements: list[str],
    ) -> list[str]:
        """
        Generate suggested test cases from issue keywords
        and explicit requirements.
        """

        text = f"{title}\n{description}".lower()

        tests = []

        if any(
            word in text
            for word in [
                "divide",
                "division",
                "dividing",
            ]
        ):
            tests.append(
                "Test division with a non-zero divisor."
            )

        if any(
            phrase in text
            for phrase in [
                "division by zero",
                "divide by zero",
                "zero divisor",
            ]
        ):
            tests.append(
                "Test the expected behavior when the divisor is zero."
            )

        if any(
            word in text
            for word in [
                "invalid input",
                "validation",
                "validate",
            ]
        ):
            tests.append(
                "Test invalid inputs and expected validation behavior."
            )

        if any(
            word in text
            for word in [
                "crash",
                "exception",
                "error",
                "bug",
            ]
        ):
            tests.append(
                "Add a regression test for the reported failure."
            )

        if requirements:
            tests.append(
                "Verify that every explicit acceptance criterion is satisfied."
            )

        # Remove duplicates while preserving order.
        return list(dict.fromkeys(tests))

    # -----------------------------------------------------
    # DETECT AMBIGUITIES
    # -----------------------------------------------------

    @staticmethod
    def _detect_ambiguities(
        title: str,
        description: str,
        requirements: list[str],
    ) -> list[str]:
        """
        Identify obvious missing or vague information.
        """

        ambiguities = []

        if not description.strip():
            ambiguities.append(
                "The issue has no description. "
                "The expected behavior needs clarification."
            )

        vague_phrases = [
            "doesn't work",
            "does not work",
            "not working",
            "fix this",
            "make it better",
            "improve it",
            "something is wrong",
        ]

        combined_text = (
            f"{title}\n{description}"
        ).lower()

        if any(
            phrase in combined_text
            for phrase in vague_phrases
        ):
            ambiguities.append(
                "The issue contains vague wording. "
                "Request the exact expected and actual behavior."
            )

        if description.strip() and not requirements:
            ambiguities.append(
                "No explicit acceptance criteria were found. "
                "Confirm how the fix should be verified."
            )

        if len(title.strip()) < 8:
            ambiguities.append(
                "The issue title may not provide enough context."
            )

        return ambiguities

    # -----------------------------------------------------
    # DETERMINE PRIORITY
    # -----------------------------------------------------

    @staticmethod
    def _determine_priority(
        title: str,
        description: str,
        labels: list[str],
    ) -> str:
        """
        Estimate priority using explicit labels and keywords.

        This is a heuristic estimate, not a verified business
        priority.
        """

        label_text = " ".join(labels).lower()

        if any(
            term in label_text
            for term in [
                "priority: critical",
                "priority-critical",
                "critical",
            ]
        ):
            return "critical"

        if any(
            term in label_text
            for term in [
                "priority: high",
                "priority-high",
                "high priority",
            ]
        ):
            return "high"

        if any(
            term in label_text
            for term in [
                "priority: low",
                "priority-low",
                "low priority",
            ]
        ):
            return "low"

        text = f"{title}\n{description}".lower()

        if any(
            phrase in text
            for phrase in [
                "data loss",
                "security vulnerability",
                "remote code execution",
                "system is down",
            ]
        ):
            return "critical"

        if any(
            phrase in text
            for phrase in [
                "crashes",
                "application crash",
                "blocking all users",
                "production outage",
            ]
        ):
            return "high"

        return "medium"

    # -----------------------------------------------------
    # MAIN ANALYSIS METHOD
    # -----------------------------------------------------

    def analyze(
        self,
        issue: IssueInput,
    ) -> IssueAnalysis:
        """
        Convert a raw issue into a structured analysis.
        """

        title = self._normalize_text(issue.title)
        description = issue.description.strip()

        # Extract explicit requirements.
        requirements = self._extract_requirements(
            description
        )

        # Extract all Markdown bullet points.
        bullet_points = self._extract_bullet_points(
            description
        )

        # Use explicit requirements first. If none exist,
        # use general bullet points as tentative requirements.
        expected_behavior = (
            requirements
            if requirements
            else bullet_points
        )

        # Derive a concise problem description.
        if description:
            problem = self._normalize_text(description)
        else:
            problem = (
                f"The issue title is '{title}', "
                "but no description was provided."
            )

        # Identify candidate components.
        affected_components = self._identify_components(
            title,
            description,
        )

        # Generate test suggestions.
        test_requirements = (
            self._generate_test_requirements(
                title,
                description,
                requirements,
            )
        )

        # Identify missing information.
        ambiguities = self._detect_ambiguities(
            title,
            description,
            requirements,
        )

        # Estimate priority.
        priority = self._determine_priority(
            title,
            description,
            issue.labels,
        )

        # Build and validate the structured result.
        return IssueAnalysis(
            title=title,
            issue_number=issue.issue_number,
            problem=problem,
            expected_behavior=expected_behavior,
            acceptance_criteria=requirements,
            affected_components=affected_components,
            test_requirements=test_requirements,
            ambiguities=ambiguities,
            priority=priority,
            labels=issue.labels,
        )


# =========================================================
# RUN INTERACTIVELY
# =========================================================

def main():

    print("\n========================================")
    print(" PHASE 4: ISSUE UNDERSTANDING AGENT")
    print("========================================")

    title = input("\nEnter issue title: ").strip()

    print(
        "\nEnter issue description."
        "\nType END on a new line when finished."
    )

    description_lines = []

    while True:

        line = input()

        if line.strip().upper() == "END":
            break

        description_lines.append(line)

    description = "\n".join(description_lines)

    labels_input = input(
        "\nEnter labels separated by commas (optional): "
    ).strip()

    labels = [
        label.strip()
        for label in labels_input.split(",")
        if label.strip()
    ]

    issue = IssueInput(
        title=title,
        description=description,
        labels=labels,
    )

    analyzer = IssueAnalyzer()

    analysis = analyzer.analyze(issue)

    print("\n========================================")
    print(" STRUCTURED ISSUE ANALYSIS")
    print("========================================")

    print(
        analysis.model_dump_json(indent=2)
    )


if __name__ == "__main__":
    main()