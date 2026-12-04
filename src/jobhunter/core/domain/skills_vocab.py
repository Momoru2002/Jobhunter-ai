"""Kosakata skill bawaan (sengaja terbatas dan eksplisit).

Dapat diperluas lewat config di versi berikutnya.
"""

from __future__ import annotations

from jobhunter.core.domain.normalize import extract_skills, normalize_skill

_RAW = """
python java javascript typescript go rust c c++ c# php ruby kotlin swift scala sql bash
html css react vue angular svelte next.js node.js express django flask fastapi spring laravel
rails .net flutter react native android ios
postgresql mysql sqlite mongodb redis elasticsearch kafka rabbitmq
docker kubernetes terraform ansible aws gcp azure linux git github actions cicd jenkins nginx
rest api graphql grpc microservices
machine learning deep learning natural language processing computer vision pytorch tensorflow
scikit-learn pandas numpy spark airflow dbt tableau power bi excel
llm langchain prompt engineering rag
agile scrum jira figma testing pytest selenium playwright
data analysis data engineering etl devops security
"""

SKILL_VOCABULARY: set[str] = {normalize_skill(t) for t in _RAW.split() if t}
# Skill multi-kata (token di atas terpecah per spasi), tambahkan secara eksplisit.
SKILL_VOCABULARY |= {
    "machine learning", "deep learning", "natural language processing", "computer vision",
    "react native", "github actions", "prompt engineering", "data analysis", "data engineering",
    "power bi", "scikit-learn", "next.js", "node.js",
}
# Token tunggal yang hanya bermakna sebagai bagian frasa harus dibuang agar tidak salah deteksi.
SKILL_VOCABULARY -= {"machine", "learning", "deep", "natural", "language", "processing",
                     "computer", "vision", "native", "actions", "prompt", "engineering",
                     "analysis", "power", "bi", "data", "rest", "api", "security", "testing",
                     "c", "go"}
SKILL_VOCABULARY |= {"rest api", "go", "c"}

_PREFERRED_MARKERS = ("nice to have", "nice-to-have", "preferred", "bonus", "a plus", "plus:",
                      "diutamakan", "nilai tambah", "good to have")


def skills_from_description(text: str) -> tuple[list[str], list[str]]:
    """Heuristik: skill sebelum penanda 'nice to have/preferred' dianggap wajib, sesudahnya preferred.

    Ini tebakan berbasis teks, bukan data terstruktur dari sumber; hasilnya hanya sebagai bantuan.
    """
    low = text.lower()
    cut = min((i for m in _PREFERRED_MARKERS if (i := low.find(m)) != -1), default=-1)
    if cut == -1:
        return sorted(extract_skills(text, SKILL_VOCABULARY)), []
    required = set(extract_skills(text[:cut], SKILL_VOCABULARY))
    preferred = set(extract_skills(text[cut:], SKILL_VOCABULARY)) - required
    return sorted(required), sorted(preferred)
