# 每月文献检索并导入 Zotero

每月从 PubMed 检索目标期刊(每刊 top 50)与 MIMIC 标题文献(top 20),
将元数据导入 Zotero 分类: `文献日常阅读/YYYYMM/<期刊 或 MIMIC>`。

## 功能
- 7 本目标期刊: Anesthesia and analgesia / British journal of anaesthesia /
  Anesthesiology / European journal of anaesthesiology / JAMA / Lancet / NEJM
- 每刊最多 50 篇(仅含摘要)
- 额外检索标题含 `MIMIC` 的文献 top 20
- 自动创建分类层级: `文献日常阅读` -> `YYYYMM` -> 各期刊/MIMIC 子分类
- 只导入元数据(标题/作者/摘要/DOI/PMID/链接), PDF 自行添加
- 不去重, 由用户后期手动处理

## 环境变量
| 变量 | 说明 |
|------|------|
| `ZOTERO_API_KEY` | Zotero Web API 密钥(zotero.org/settings/keys) |
| `ZOTERO_LIBRARY_ID` | Zotero 个人库 ID |
| `ZOTERO_LIBRARY_TYPE` | 固定 `user`(个人库) |
| `ENTREZ_EMAIL` | PubMed/NCBI 需要的邮箱 |

## 本地运行
```bash
pip install -r requirements.txt
# Windows (PowerShell)
$env:ZOTERO_API_KEY="..."
$env:ZOTERO_LIBRARY_ID="..."
$env:ENTREZ_EMAIL="you@example.com"
python run_import.py
```

## GitHub Actions 自动运行
1. 将仓库上传到 GitHub。
2. 在 `Settings -> Secrets and variables -> Actions` 添加:
   - `ZOTERO_API_KEY`
   - `ZOTERO_LIBRARY_ID`
   - `ENTREZ_EMAIL`
3. 工作流每月 1 号 02:00 UTC(北京时间约 10:00)自动运行,
   也可在 `Actions` 页面点 `Run workflow` 手动触发。

> 注意: 放 GitHub 自动运行必须使用 Zotero **Web API**(而非本地 `localhost:23119` API),
> 因为 GitHub Actions 运行在云端, 无法访问你本机 Zotero。
