"""
每月文献检索并导入 Zotero。

流程:
  PubMed 期刊检索(每刊 top 50 有摘要)
  + PubMed MIMIC 标题检索(top 20)
  -> 写入 Zotero 分类: <ROOT_COLLECTION>/YYYYMM/<期刊 或 MIMIC>

使用 Zotero Web API(pyzotero)。本机可手动运行, 也可 GitHub Actions 定时运行。
不自动去重, 重复由用户后期手动处理。只导入元数据, PDF 自行添加。
"""
import os
import re
import time
import datetime
from Bio import Entrez, Medline
from pyzotero import zotero

# ================= 配置 =================
Entrez.email = os.environ.get("ENTREZ_EMAIL", "wangxuntao1997@gmail.com")

TARGET_JOURNALS = [
    "Anesthesia and analgesia",
    "British journal of anaesthesia",
    "Anesthesiology",
    "European journal of anaesthesiology",
    "JAMA",
    "Lancet",
    "The New England journal of medicine",
]

# 子分类名(英文避免乱码)
JOURNAL_COLLECTION_NAMES = {
    "Anesthesia and analgesia": "Anesthesia-analgesia",
    "British journal of anaesthesia": "BJA",
    "Anesthesiology": "Anesthesiology",
    "European journal of anaesthesiology": "EJA",
    "JAMA": "JAMA",
    "Lancet": "Lancet",
    "The New England journal of medicine": "NEJM",
}

PER_JOURNAL_LIMIT = 50
MIMIC_LIMIT = 20
MIMIC_QUERY = '"MIMIC"[Title]'          # 标题含 MIMIC(含 MIMIC-IV)
MIMIC_COLLECTION_NAME = "MIMIC"
ROOT_COLLECTION = "文献日常阅读"
# 固定根分类 key(来自 query_collections.py), 首选用它, 避免重复建分类
ROOT_COLLECTION_KEY = os.environ.get("ROOT_COLLECTION_KEY", "")

ZOTERO_API_KEY = os.environ.get("ZOTERO_API_KEY")
ZOTERO_LIBRARY_ID = os.environ.get("ZOTERO_LIBRARY_ID")
ZOTERO_LIBRARY_TYPE = os.environ.get("ZOTERO_LIBRARY_TYPE", "user")


# ================= PubMed 检索 =================
def month_yyyymm():
    """返回上个月的 (YYYYMM, YYYY/MM), 用于分类目录名和检索日期。"""
    today = datetime.date.today()
    prev = today.replace(day=1) - datetime.timedelta(days=1)
    return prev.strftime("%Y%m"), prev.strftime("%Y/%m")


def fetch_pubmed(term, retmax, label):
    """从 PubMed 拉取题录(Medline 格式)。"""
    print(f"[{label}] 检索: {term} (limit {retmax})")
    try:
        handle = Entrez.esearch(db="pubmed", term=term, retmax=retmax)
        rec = Entrez.read(handle)
        handle.close()
        ids = rec["IdList"]
        if not ids:
            return []
        handle = Entrez.efetch(db="pubmed", id=ids, rettype="medline", retmode="text")
        records = list(Medline.parse(handle))
        handle.close()
        time.sleep(0.34)  # NCBI 限速
        return records
    except Exception as e:
        print(f"  Error fetching {label}: {e}")
        return []


# ================= Zotero =================
def get_or_create_collection(z, name, parent_key=None):
    """按名字(+父分类)查找分类, 不存在则创建。"""
    for c in z.everything(z.collections()):
        data = c["data"]
        existing_parent = data.get("parentCollection") or None
        if data["name"] == name and existing_parent == parent_key:
            return data["key"]
    payload = [{"name": name}]
    if parent_key:
        payload[0]["parentCollection"] = parent_key
    resp = z.create_collections(payload)
    key = extract_key_from_write(resp)
    if not key:
        raise RuntimeError(f"创建分类失败: {name} -> {resp}")
    return key


def build_zotero_item(art, journal_name):
    """把 Medline 题录转成 Zotero journalArticle 条目(仅元数据)。"""
    title = art.get("TI", "")
    creators = []
    for au in art.get("AU", []):
        parts = re.split(r"\s+", au, maxsplit=1)
        if len(parts) == 2:
            creators.append({"creatorType": "author",
                             "lastName": parts[0], "firstName": parts[1]})
        else:
            creators.append({"creatorType": "author",
                             "lastName": au, "firstName": ""})
    # 提取 DOI
    doi = ""
    for d in art.get("AID", []):
        if d.endswith("[doi]"):
            doi = d.replace("[doi]", "").strip()
            break
    pmid = art.get("PMID", "")
    return {
        "itemType": "journalArticle",
        "title": title,
        "creators": creators,
        "publicationTitle": journal_name,
        "date": art.get("DP", ""),
        "abstractNote": art.get("AB", ""),
        "DOI": doi,
        "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else "",
        "extra": f"PMID: {pmid}".strip(),
    }

def extract_key_from_write(resp):
    """从 create_items / create_collections 返回中提取第一个 key, 兼容不同 pyzotero 版本。"""
    if isinstance(resp, list):
        resp = resp[0] if resp else {}
    if not isinstance(resp, dict):
        return None
    # 新版: {"success": {"0": "KEY"}}
    success = resp.get("success")
    if isinstance(success, dict) and success:
        first = next(iter(success.values()))
        return first if isinstance(first, str) else first.get("key")
    # 旧版: {"successful": {"0": {"key": "KEY"}}}
    successful = resp.get("successful")
    if isinstance(successful, dict) and successful:
        first = next(iter(successful.values()))
        return first if isinstance(first, str) else first.get("key")
    return None

def import_articles(z, collection_key, articles, journal_name):
    """批量导入元数据, 返回新增数(不去重)。"""
    created = 0
    for art in articles:
        pmid = art.get("PMID", "")
        if not pmid:
            continue
        item = build_zotero_item(art, journal_name)
        try:
            resp = z.create_items([item])          # 必须传列表
            key = extract_key_from_write(resp)     # 兼容 list/dict
            if not key:
                print(f"  导入失败 PMID={pmid}: 无法获取 key, resp={resp}")
                continue
            z.addto_collection(collection_key, [key])
            created += 1
            time.sleep(0.3)
        except Exception as e:
            print(f"  导入失败 PMID={pmid}: {e}")
    return created


# ================= 主程序 =================
def main():
    if not (ZOTERO_API_KEY and ZOTERO_LIBRARY_ID):
        raise SystemExit("缺少环境变量 ZOTERO_API_KEY / ZOTERO_LIBRARY_ID")

    month_key, query_month = month_yyyymm()
    z = zotero.Zotero(ZOTERO_LIBRARY_ID, ZOTERO_LIBRARY_TYPE, ZOTERO_API_KEY)

    # 优先用固定根分类 key, 否则按名字找/建
    if ROOT_COLLECTION_KEY:
        root_key = ROOT_COLLECTION_KEY
    else:
        root_key = get_or_create_collection(z, ROOT_COLLECTION, parent_key=None)
    month_coll = get_or_create_collection(z, month_key, parent_key=root_key)
    print(f"分类根: {ROOT_COLLECTION} ({root_key}) / {month_key}")

    total = 0

    # 1. 各目标期刊
    for journal in TARGET_JOURNALS:
        term = (f'"{journal}"[Journal] AND "{query_month}"[Date - Publication] '
                f"AND hasabstract[text]")
        arts = fetch_pubmed(term, PER_JOURNAL_LIMIT, journal)
        if not arts:
            print(f"  {journal}: 无结果")
            continue
        coll = get_or_create_collection(
            z, JOURNAL_COLLECTION_NAMES[journal], parent_key=month_coll)
        n = import_articles(z, coll, arts, journal)
        total += n
        print(f"  {journal}: 检出 {len(arts)} 篇, 新增 {n} 篇")

    # 2. MIMIC 标题检索
    term = f'{MIMIC_QUERY} AND "{query_month}"[Date - Publication]'
    arts = fetch_pubmed(term, MIMIC_LIMIT, "MIMIC")
    if arts:
        coll = get_or_create_collection(z, MIMIC_COLLECTION_NAME, parent_key=month_coll)
        n = import_articles(z, coll, arts, "MIMIC")
        total += n
        print(f"  MIMIC: 检出 {len(arts)} 篇, 新增 {n} 篇")

    print(f"完成。本次共新增 {total} 篇。")


if __name__ == "__main__":
    main()
