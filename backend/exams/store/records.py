from dataclasses import asdict, dataclass, field, fields

from exams.core.clock import utc_now

STATUS_VERIFIED = "Verified"
STATUS_UNVERIFIED = "Unverified"
ROLES = ["user", "maintainer", "admin"]
PANEL_KINDS = ["scenario", "case_study"]
QUESTION_TYPES = ["multiple_choice", "dropdown", "drag_drop", "statements", "answer_reveal"]


def now_iso():
    return utc_now().isoformat()


class Record:
    @classmethod
    def from_dict(cls, data):
        names = {item.name for item in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in names})

    def to_dict(self):
        return asdict(self)


DEFAULT_PAYLOAD = {
    "choices": [],
    "answers": [],
    "blanks": [],
    "statements": [],
    "columns": [],
    "slots": [],
    "items": [],
    "template": "",
    "templateMode": "",
    "reuse": False,
}


def full_payload(payload):
    """Every key a consumer reads, so questions converted by edits or older writes look like imported ones."""
    return {**DEFAULT_PAYLOAD, **payload}


@dataclass
class Provider(Record):
    slug: str
    name: str
    website_url: str = ""
    logo: str = ""
    levels: list = field(default_factory=list)  # the provider's own certification levels, lowest first
    deleted_at: str = ""


@dataclass
class Exam(Record):
    provider: str
    slug: str
    code: str
    title: str
    is_retired: bool = False
    description: str = ""
    official_url: str = ""
    level: str = ""  # one of the provider's levels, or empty
    areas: list = field(default_factory=list)
    last_area_id: int = 0  # the highest area id ever given out, so a removed area's id is never reused
    counts: dict = field(default_factory=lambda: {"questions": 0, STATUS_VERIFIED: 0, STATUS_UNVERIFIED: 0})
    version: str = ""
    digest: dict = field(
        default_factory=dict
    )  # hashes of the questions and case studies, kept by recount for the PDF fingerprints
    source_hash: str = ""  # of the source files at the last full import, to skip importing the same files again
    deleted_at: str = ""

    def take_area_id(self):
        self.last_area_id = max(self.last_area_id, *(area["id"] for area in self.areas), 0) + 1
        return self.last_area_id

    def replace_areas(self, areas):
        self.last_area_id = max(self.last_area_id, *(area["id"] for area in self.areas), 0)
        self.areas = areas


@dataclass
class Panel(Record):
    exam: str
    id: str
    kind: str
    ref: str
    title: str
    html: str = ""
    markdown: str = ""
    created_by: str = ""


@dataclass
class Question(Record):
    exam: str
    number: int
    type: str
    status: str = STATUS_VERIFIED
    stem: str = ""
    explanation: str = ""
    answer_text: str = ""
    payload: dict = field(default_factory=dict)
    flags: dict = field(default_factory=dict)
    panel_id: str = ""
    panel_kind: str = ""
    area_id: int = 0
    accepted: str = ""  # comma-separated ids of problems a reviewer accepted
    deleted_at: str = ""  # a deleted question is hidden everywhere until an admin restores or removes it
    deleted_by: str = ""
    retired: bool = False  # an inactive question: hidden from practice unless asked for, never deleted
    retired_by: str = ""
    retired_at: str = ""
    retired_reason: str = ""
    created_by: str = ""
    created_at: str = field(default_factory=now_iso)
    updated_by: str = ""
    updated_at: str = ""
    verified_by: str = ""
    verified_at: str = ""
    loaded_by: str = (
        ""  # who ran the auto-approved bank load that made the question; it counts as imported, not as a submission
    )
    source_pages: list = field(
        default_factory=list
    )  # [{page, url}]: PDF pages the question was read from, until a reviewer has checked it
    source_file: str = ""
    source_url: str = ""  # where an import file said the question came from; exported, never shown
    previous: dict = field(
        default_factory=dict
    )  # the version before the verifier changed the question, until an admin accepts or restores it

    @property
    def id(self):
        return f"{self.exam}.{self.number}"


@dataclass
class Flag(Record):
    """A user's report that a question is retired (no longer valid) or has a wrong answer, answered by a maintainer."""

    exam: str
    number: int
    id: str
    kind: str
    reason: str
    user: str
    username: str
    link: str = ""
    status: str = "open"
    created_at: str = field(default_factory=now_iso)
    resolved_by: str = ""
    resolved_at: str = ""
    note: str = ""
    retired_question: bool = False
    seen_at: str = ""
    messages: list = field(default_factory=list)  # the conversation: {id, role, username, text, at}
    edited_at: str = ""
    proposal: dict = field(default_factory=dict)  # a sync conflict: {fields, origin} of the version that lost


@dataclass
class SyncSetting(Record):
    """The hash of an exam's or provider's settings that both systems held when they last agreed."""

    key: str
    hash: str


@dataclass
class SyncPair(Record):
    """One question both systems hold and the hashes of its content on each side when they last agreed."""

    exam: str
    local: int
    peer: int
    local_hash: str
    peer_hash: str


@dataclass
class ExportRecord(Record):
    exam: str
    key: str
    options: dict
    status: str = "queued"
    source_version: str = ""
    requested_at: str = field(default_factory=now_iso)
    generated_at: str = ""
    size: int = 0
    error: str = ""


@dataclass
class BackupRequest(Record):
    id: str
    status: str = "queued"
    requested_by: str = ""
    requested_at: str = field(default_factory=now_iso)
    started_at: str = ""
    finished_at: str = ""
    stamp: str = ""
    error: str = ""
    include_exports: bool = False


@dataclass
class QuestionCheck(Record):
    """What the verifier agent concluded about one question; a pilot stores it without changing the question."""

    exam: str
    number: int
    verdict: str  # ok, outdated, answer_differs, ambiguous or inconclusive
    proposed_answer: str = ""
    explanation: str = ""
    sources: list = field(default_factory=list)  # [{url, title, quote}]
    confidence: float = 0.0
    model: str = ""
    run_id: str = ""
    text_hash: str = ""  # of the question when it was checked; a change makes the check stale
    seconds: float = 0.0
    checked_at: str = field(default_factory=now_iso)
    applied: bool = False  # the verifier changed the question as this check proposed


@dataclass
class Progress(Record):
    user: str
    exam: str
    results: dict = field(default_factory=dict)
    responses: dict = field(default_factory=dict)
    last_number: int = 0
    updated_at: str = ""


@dataclass
class Study(Record):
    """What one person knows and thinks of the questions of one exam, shared by every study mode."""

    user: str
    exam: str
    questions: dict = field(
        default_factory=dict
    )  # "number" -> {box, last, last_at, practice|exam|cards: [good, partial, wrong]}
    tags: dict = field(default_factory=dict)  # tag name -> [numbers]
    marked: list = field(default_factory=list)  # numbers the person marked as difficult
    hidden: dict = field(default_factory=dict)  # "number" -> when the person hid the question for themselves
    updated_at: str = ""


@dataclass
class Attempt(Record):
    user: str
    exam: str
    id: str
    taken_at: str
    points: int
    max_points: int
    questions: int
    time_limit: int
    time_used: int
    finished_by: str


@dataclass
class User(Record):
    id: str
    username: str
    display_name: str = ""
    email: str = ""
    role: str = "user"
    preferences: dict = field(default_factory=dict)
    maintained_exams: list = field(default_factory=list)
    password_hash: str = ""
    last_seen_at: str = ""  # refreshed at most every SEEN_INTERVAL while the person uses the app
    is_authenticated = True
    is_active = True

    @property
    def is_admin(self):
        return self.role == "admin"

    @property
    def shown_name(self):
        return self.display_name or self.username
