"""@qase.* tags set on a Feature or a Rule apply to its scenarios."""

from behave.parser import parse_feature

from qase.behave.utils import filter_scenarios, parse_scenario


def _scenarios(text):
    feature = parse_feature(text, filename="features/auth.feature")
    return {s.name: s for s in feature.walk_scenarios(with_outlines=False)}


FEATURE = """@qase.tags:smoke @qase.suite:Auth @qase.fields:{"severity":"major"}
Feature: Authentication

  @qase.id:1 @qase.tags:regression @qase.fields:{"priority":"high"}
  Scenario: Login
    Given a step

  Scenario: Logout
    Given a step

  @qase.suite:Other
  Scenario: Elsewhere
    Given a step

  Scenario Outline: With <role>
    Given a step
    Examples:
      | role  |
      | admin |

  @qase.tags:rule
  Rule: Sessions
    Scenario: Expired session
      Given a step
"""


def test_feature_tags_are_merged_with_scenario_tags():
    result = parse_scenario(_scenarios(FEATURE)["Login"])

    assert result.tags == ["smoke", "regression"]
    assert result.fields["severity"] == "major"
    assert result.fields["priority"] == "high"
    assert [s.title for s in result.relations.suite.data] == ["Auth"]
    assert result.testops_ids == [1]


def test_a_scenario_without_tags_inherits_the_feature_tags():
    result = parse_scenario(_scenarios(FEATURE)["Logout"])

    assert result.tags == ["smoke"]
    assert [s.title for s in result.relations.suite.data] == ["Auth"]


def test_a_scenario_suite_replaces_the_feature_suite():
    result = parse_scenario(_scenarios(FEATURE)["Elsewhere"])

    assert [s.title for s in result.relations.suite.data] == ["Other"]


def test_rule_tags_apply_to_its_scenarios():
    result = parse_scenario(_scenarios(FEATURE)["Expired session"])

    assert result.tags == ["smoke", "rule"]


def test_outline_scenarios_inherit_the_feature_tags():
    name = next(n for n in _scenarios(FEATURE) if n.startswith("With admin"))
    result = parse_scenario(_scenarios(FEATURE)[name])

    assert result.tags == ["smoke"]


def test_scenario_ids_replace_feature_ids():
    scenarios = _scenarios("""@qase.project_id.PROJ1:100
Feature: User management

  Scenario: Create user
    Given a step

  @qase.project_id.PROJ2:200
  Scenario: Delete user
    Given a step
""")

    create = parse_scenario(scenarios["Create user"])
    delete = parse_scenario(scenarios["Delete user"])

    assert create.testops_project_mapping == {"PROJ1": [100]}
    assert delete.testops_project_mapping == {"PROJ2": [200]}


def test_feature_ignore_applies_to_every_scenario():
    scenarios = _scenarios("""@qase.ignore
Feature: Experimental

  Scenario: Work in progress
    Given a step
""")

    assert parse_scenario(scenarios["Work in progress"]).ignore is True


def test_test_plan_selection_uses_feature_ids():
    scenarios = _scenarios("""@qase.id:5
Feature: Billing

  Scenario: Invoice
    Given a step
""")

    assert filter_scenarios([5], list(scenarios.values())) == [scenarios["Invoice"]]
