from typing import Any, Dict, List, Tuple

from app.docs_manager.metadata import docs_metadata_manager


ADMIN_ROLES = {"admin", "administrator", "reviewer", "auditor"}


def normalize_role(role: str = "") -> str:
    return (role or "admin").strip().lower() or "admin"


def normalize_department(department: str = "") -> str:
    return (department or "").strip()


def can_access_document(document: Dict[str, Any], role: str = "", department: str = "") -> bool:
    role = normalize_role(role)
    department = normalize_department(department)
    if role in ADMIN_ROLES:
        return True
    doc_department = normalize_department(document.get("source_department", ""))
    return not doc_department or (department and doc_department == department)


def filter_documents(documents: List[Dict[str, Any]], role: str = "", department: str = "") -> List[Dict[str, Any]]:
    return [document for document in documents if can_access_document(document, role=role, department=department)]


def filter_evidence_by_access(
    evidence: List[Dict[str, Any]],
    role: str = "",
    department: str = "",
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    documents = {
        document["file_path"]: document
        for document in docs_metadata_manager.get_all_documents()
    }
    allowed = []
    denied = []
    for item in evidence:
        if item.get("source") != "document_rag":
            allowed.append(item)
            continue
        document = documents.get(item.get("source_file", ""))
        if document and not can_access_document(document, role=role, department=department):
            denied.append(item)
            continue
        allowed.append(item)
    return allowed, denied
