"""The issue tracker behind support requests (T-05H-T05): an interface, GitHub, and a fake.

``IssueTracker`` is what the support services call — ``create_issue(title, body, labels)``
returning the issue's number and address. ``tracker()`` returns the configured one:

- ``github`` — GitHub's REST API, ``POST /repos/{NUMO9_SUPPORT_GITHUB_REPO}/issues`` with
  ``NUMO9_SUPPORT_GITHUB_TOKEN`` (a fine-grained token with *Issues: read and write* on the one
  repository). The only network client; never used by the tests;
- ``memory`` — ``MemoryTracker``: issues kept in the process (tests, local development);
- empty (default when no token is set) — ``NotConfigured``: every call raises
  ``TrackerError``, so requests stay ``pending`` in Numo9 (never lost) and the console shows them.

A failure raises ``TrackerError`` with a short reason; the caller keeps the request and retries
later (``services.push_pending``).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from django.conf import settings

API = "https://api.github.com"


class TrackerError(RuntimeError):
    """The tracker could not create the issue (reason in the message, no secrets)."""


@dataclass(frozen=True)
class CreatedIssue:
    number: int
    url: str


class IssueTracker(Protocol):
    def create_issue(self, title: str, body: str, labels: Sequence[str]) -> CreatedIssue: ...


@dataclass
class MemoryIssue:
    number: int
    title: str
    body: str
    labels: list[str]


@dataclass
class MemoryTracker:
    """In-process tracker (tests, development). ``fail`` makes the next calls raise."""

    issues: list[MemoryIssue] = field(default_factory=list)
    fail: str = ""
    repo: str = "numo9/numo9"

    def create_issue(self, title: str, body: str, labels: Sequence[str]) -> CreatedIssue:
        if self.fail:
            raise TrackerError(self.fail)
        number = len(self.issues) + 1
        self.issues.append(MemoryIssue(number, title, body, list(labels)))
        return CreatedIssue(number, f"https://github.com/{self.repo}/issues/{number}")


class NotConfigured:
    def create_issue(self, title: str, body: str, labels: Sequence[str]) -> CreatedIssue:
        raise TrackerError("The GitHub tracker is not configured (NUMO9_SUPPORT_GITHUB_*).")


@dataclass(frozen=True)
class GitHubTracker:
    repo: str
    token: str
    timeout: float = 15.0

    def create_issue(  # pragma: no cover — network; the tests use MemoryTracker
        self, title: str, body: str, labels: Sequence[str]
    ) -> CreatedIssue:
        request = urllib.request.Request(  # noqa: S310 — fixed https address
            f"{API}/repos/{self.repo}/issues",
            data=json.dumps({"title": title, "body": body, "labels": list(labels)}).encode(),
            method="POST",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "numo9-support",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                answer = json.loads(response.read().decode())
        except urllib.error.HTTPError as error:
            raise TrackerError(f"GitHub answered {error.code}") from None
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            raise TrackerError(f"GitHub unreachable: {type(error).__name__}") from None
        return CreatedIssue(int(answer["number"]), str(answer["html_url"]))


_memory = MemoryTracker()


def memory_tracker() -> MemoryTracker:
    """The process's memory tracker (tests reset it with ``memory_tracker().issues.clear()``)."""
    return _memory


def tracker() -> IssueTracker:
    kind = getattr(settings, "NUMO9_SUPPORT_TRACKER", "") or (
        "github" if getattr(settings, "NUMO9_SUPPORT_GITHUB_TOKEN", "") else ""
    )
    if kind == "memory":
        return _memory
    if kind == "github":
        return GitHubTracker(
            repo=settings.NUMO9_SUPPORT_GITHUB_REPO, token=settings.NUMO9_SUPPORT_GITHUB_TOKEN
        )
    return NotConfigured()
