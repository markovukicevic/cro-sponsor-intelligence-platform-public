"""Conservative specialty matching for visible evidence in the active profile."""
import re

from sqlalchemy import Text, cast, func, or_, select

from app.models import Evidence, SourceRecord, Study
from app.profiles import ACTIVE_PROFILE


def pattern():
    terms = list(dict.fromkeys(ACTIVE_PROFILE.market.indications + ACTIVE_PROFILE.scoring_fit_terms))
    return r"\m(" + "|".join(re.escape(term) for term in terms) + r")\M" if terms else r"(?!)"


def study_matches():
    return or_(Study.title.op("~*")(pattern()),
               cast(Study.registry_payload["conditions"], Text).op("~*")(pattern()))


def source_matches(include_claims=False):
    content = (SourceRecord.title + " " + func.coalesce(SourceRecord.metadata_json["summary"].astext, "")
               + " " + func.coalesce(SourceRecord.metadata_json["project_description"].astext, "")
               + " " + func.coalesce(SourceRecord.metadata_json["notice_description"].astext, "")
               + " " + func.coalesce(cast(SourceRecord.metadata_json["conditions"], Text), ""))
    if include_claims:
        content = (content + " " + func.coalesce(Evidence.claims["summary"].astext, "")
                   + " " + func.coalesce(Evidence.claims["project_description"].astext, "")
                   + " " + func.coalesce(cast(Evidence.claims["conditions"], Text), ""))
    return content.op("~*")(pattern())


def program_matches(program_id):
    return (select(Evidence.id).join(SourceRecord, SourceRecord.id == Evidence.source_record_id)
            .where(Evidence.program_id == program_id, source_matches(True),
                   or_(SourceRecord.metadata_json["review_status"].astext.is_(None),
                       SourceRecord.metadata_json["review_status"].astext == "confirmed"))
            .correlate_except(Evidence, SourceRecord).exists())
