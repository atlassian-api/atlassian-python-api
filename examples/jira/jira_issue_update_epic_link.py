"""Link issues to an epic (Jira Server / Data Center)"""

from atlassian.jira import Jira

# the Issues which we want to place to a certain EPIC
update_issues = ["ARA-1233", "ARA-1234"]


def main():
    jira = Jira(url="https://jira.example.com/", username="user", password="pass123")
    target_epic_issue_key = "ARA-1314"

    # The Agile API links the issues to the epic in one request. Unlike writing the
    # "Epic Link" custom field with update_issue_field(), it does not require the field
    # to be on the issue's edit screen, so it avoids the error
    # "Field 'customfield_XXXXX' cannot be set. It is not on the appropriate screen, or unknown."
    jira.move_issues_to_epic(target_epic_issue_key, update_issues)
    print(f"linked {', '.join(update_issues)} to {target_epic_issue_key}")

    # To unlink them again:
    # jira.remove_issues_from_epic(update_issues)


if __name__ == "__main__":
    main()
