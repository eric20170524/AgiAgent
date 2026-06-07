import os
import re
from datetime import date, datetime
from typing import Any, Dict, List, Tuple


def _parse_date(value: str) -> date | None:
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def is_document_expired(document: Dict[str, Any], today: date | None = None) -> bool:
    expiry = _parse_date(document.get("expiry_date", ""))
    if not expiry:
        return False
    return expiry < (today or date.today())


def document_group_key(document: Dict[str, Any]) -> Tuple[str, str, str]:
    filename = os.path.splitext(os.path.basename(document.get("file_path", "")))[0].lower()
    filename = re.sub(r"(\b|[_\-.])v?\d+(\.\d+)*(\b|[_\-.])", "_", filename)
    filename = re.sub(r"\d{4}[-_.]?\d{1,2}[-_.]?\d{1,2}", "_", filename)
    filename = re.sub(r"[_\-\s]+", "_", filename).strip("_")
    return (
        str(document.get("source_department", "") or "").strip(),
        str(document.get("category", "") or "").strip(),
        filename,
    )


def _version_key(document: Dict[str, Any]) -> Tuple[int, ...]:
    source = document.get("version") or os.path.basename(document.get("file_path", ""))
    numbers = [int(part) for part in re.findall(r"\d+", str(source))]
    return tuple(numbers) if numbers else (0,)


def _sort_key(document: Dict[str, Any]) -> Tuple[Tuple[int, ...], date, str]:
    effective = _parse_date(document.get("effective_date", "")) or date.min
    return (_version_key(document), effective, str(document.get("last_updated", "")))


def annotate_documents(documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    enabled_docs = [doc for doc in documents if doc.get("is_enabled", 1)]
    groups: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = {}
    for doc in enabled_docs:
        groups.setdefault(document_group_key(doc), []).append(doc)

    latest_by_group = {
        key: max(items, key=_sort_key)
        for key, items in groups.items()
        if items
    }

    annotated = []
    for doc in documents:
        item = dict(doc)
        key = document_group_key(item)
        group = groups.get(key, [])
        latest = latest_by_group.get(key)
        conflict_items = [other for other in group if other.get("id") != item.get("id")]
        expired = is_document_expired(item)
        is_latest = not latest or latest.get("id") == item.get("id")
        warnings = []
        if not item.get("is_enabled", 1):
            warnings.append("disabled")
        if expired:
            warnings.append("expired")
        if conflict_items:
            warnings.append("version_conflict")
        if latest and not is_latest:
            warnings.append("not_latest_version")

        item.update(
            {
                "is_expired": expired,
                "is_conflicted": bool(conflict_items),
                "is_latest_version": is_latest,
                "conflict_with": [
                    {
                        "id": other.get("id"),
                        "file_path": other.get("file_path", ""),
                        "version": other.get("version", ""),
                        "effective_date": other.get("effective_date", ""),
                    }
                    for other in conflict_items
                ],
                "latest_document_id": latest.get("id") if latest else None,
                "governance_warnings": warnings,
            }
        )
        annotated.append(item)
    return annotated


def annotate_document(document: Dict[str, Any], all_documents: List[Dict[str, Any]]) -> Dict[str, Any]:
    for item in annotate_documents(all_documents):
        if item.get("file_path") == document.get("file_path"):
            return item
    return dict(document)


def document_map_by_path(documents: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {document.get("file_path", ""): document for document in annotate_documents(documents)}
