---
name: xygg-product-upload
display_name: 后台商品批量上传
display_name_en: Backend Product Bulk Uploader
description: "把用户发来的东方红农机/拖拉机产品折页图片批量上传到 xmp.xyggyx.com/inkless 后台并创建商品。当用户一次性发来多张以机型型号命名的图片（例如 LZ2604(21)_L.png、MA704-7系列_参数表_手机版.png、4YZ-4E玉米机_L.jpg、01.jpg 整页封面）、或说「这些文件按刚才的方式上传」「发图片就上传商品」「继续下一批」「补图」「按之前流程建品」时，必须使用本技能。涵盖素材库上传、按机型分组、分类判定、轮播图与产品简介图片排序、建品、核验与补图修订。"
agent_created: true
version: 1.0.1
description_zh: "批量把东方红农机/拖拉机折页图片上传到 xmp.xyggyx.com/inkless 后台并创建商品：按机型分组、判定分类、排布轮播图与简介图、建品核验，用户只发图片即默认执行。"
description_en: "Batch-upload Dongfanghong tractor and farm-machine brochure images to the xmp.xyggyx.com/inkless admin backend and create products: group by model, classify, order carousel and intro images, then create and verify products; runs by default when the user just sends images."
---

# 后台商品批量上传（xmp.xyggyx.com）

## Overview

把「用户发一批图片」直接变成「后台已上架的商品」。全流程走后台 HTTP API，
不操作浏览器页面。用户已确认的固定要求：库存 99、已上架、轮播图 1 张主图、
主图在轮播图和简介各出现一次、简介按「主图 → 折页编号顺序 → 参数表」排列、
`detail` 与 `introduce` 一致。

用户可能一句话都不说，只发图片。此时**默认继续执行本流程**，不要反复询问；
只在 `references/rules.md` 列出的 5 类例外情形下提问。

## 开始前

1. 工作目录与源图根目录：由用户在首次使用时指定（本地绝对路径，不写入技能包）；
   临时清单、配置、日志放工作目录，各批次清单 txt 与 `手机预览/` 切片目录在源图子目录下。
2. 读 `references/history.md`：确认这批是否已完成过、有无遗留待办。
3. 读 `references/rules.md`：确认命名模式、分组与分类判定口径。
4. 首次调用先验证 token：`python scripts/xygg.py token`。token 由用户通过环境变量
   `XYGG_TOKEN` 或 `--token` 参数显式提供；失效时传入新 token 即可。

## 工作流

### Step 1 — 建立本批文件白名单

把用户消息里 `@image#N:"文件名"` 的文件名逐条抄成 `本批文件.txt`（每行一个）。
**只按这些精确文件名处理**，绝不遍历整个源目录（目录里常混着其它批次机型）。
用 Python 核对本地文件是否齐全，并按 `references/rules.md` 判断属于哪种命名模式。

若发现与既有批次文件名相同但内容不同（尤其是 `01.jpg/03.jpg/...` 整页封面），
先 `python scripts/xygg.py names --filter 01.jpg` 查重，再用 `--rename` 加批次前缀。

### Step 2 — 上传素材库

```
python scripts/xygg.py upload --dir "<源目录>" $(cat 本批文件.txt) \
    --rename 01.jpg=本批_01.jpg
```

脚本自动跳过素材库已有同名文件、输出成功/跳过/失败计数。缺图或需要裁切封面的情形
（如双页大图裁右半页作封面）用 PIL 处理后单独上传。

### Step 3 — 生成建品配置

```
python scripts/xygg.py make-config --files 本批文件.txt --dir "<源目录>" \
    --tab 15 --batch "批次名" [--cover-map covers.json] [--alias alias.json] \
    [--expect 4] -o config.json
```

`make-config` 按 `(页码, head/L/M/R)` 排序、参数表排最后、自动归并参数表组名。
整页封面不会自动进组，用 `--cover-map {"组名":"封面文件名"}` 指定；
生成后**必须逐组打印检查** `cover` 与 `intro` 顺序，必要时直接编辑 config.json。

配置结构：

```json
{
  "batch": "批次名", "tab_id": 15, "stock": 99, "status": 1,
  "groups": [
    {"name": "商品名", "tab_id": 15, "cover": "封面.jpg",
     "intro": ["封面.jpg", "组名(01)_head.jpg", "组名(01)_L.jpg"]}
  ]
}
```

`intro` 是简介图片的**有序文件名列表**（决定最终显示顺序）；
`cover` 省略时取 `intro[0]` 作轮播图。每组可单独覆盖 `tab_id`。

例外：**柴油机两图组**（`{组名}_产品介绍.png` + `{组名}_技术参数.png`，
一级类目 tab 21）正则不匹配，直接手写 config，并**显式写 `cover`**
（否则 `verify` 会跳过「主图在简介首位」检查）。详见 `references/rules.md` 模式 5。

### Step 4 — 确认分类与例外

按 `references/rules.md` 的分类决策树定 `tab_id`。结构与既往批次一致时直接沿用，
无需提问。仅在「新机型系列 / 结构不匹配 / 组内缺图 / 多出无归属图片 / 文件名冲突」时
用 AskUserQuestion 确认，一个问题里把选项和依据列清楚。

### Step 5 — 预览、建品、核验

```
python scripts/xygg.py add config.json --dry-run   # 预览每组张数与封面
python scripts/xygg.py add config.json            # 建品（同名 SKIP，可安全重跑）
python scripts/xygg.py verify config.json         # 8 项核验
```

`add` 预检素材库缺失与张数、检测一级类目（19/20）并自动「试建一组验证 tab_id」、
对已存在商品 SKIP。核验全 PASS 后，刷新后台商品列表页截图目检分类文字 / 99 / 上架 / 缩略图。

### Step 6 — 补图与修订

```
python scripts/xygg.py edit-intro 94 --append "02 - 副本.jpg" "02.jpg"   # 追加到简介末尾
python scripts/xygg.py edit-intro 82 --set 新主图.png ... --cover 新主图.png  # 整体替换
python scripts/xygg.py del 47                                           # 清理重复商品
```

`edit-intro` 保留分类/库存/上架/名称等字段，同步 `detail`，追加时自动去重。
补图前先想清楚用户是要「新建商品」还是「并入已有商品」，不确定则问。

**整批改字/换版替换**：若用户说「这些图之前已上过、图上改了字，要替换原来的图」，
这是修订已有商品，**不要新建**。完整流程见 `references/rules.md` 的
「批量替换已有商品图片」一节；工作目录已有可复用脚本
`_分析改字版映射.py` / `改字版上传.py` / `改字版替换.py` / `改字版核验.py`。
要点：判明新版本目录 → 白名单 → 用 `products()` 反查每张图的位置 →
**下载后台当前 URL 与本地同名文件做 SHA1 比对，只替换真正不同的图** →
加前缀上传拿新 URL → 按 `src` 下标精确替换并同步轮播 → 核验 + 哈希比对。
第二批（11-18）脚本更完整、自带 SHA1 分流与幂等，优先复用：
`改字版2_分析映射.py` / `改字版2_上传.py` / `改字版2_替换.py` / `改字版2_核验.py`。

### Step 7 — 记录

把本批组数、商品 ID 范围、分类决策依据、特例与遗留事项追加到
`F:\001\上传小程序商品\.workbuddy\memory\YYYY-MM-DD.md`，并更新
`references/history.md` 的累计数字与完成状态。

## 脚本速查

| 命令 | 用途 |
|---|---|
| `xygg.py token` / `tabs` | 有效 token / 分类树 |
| `xygg.py lib -o 素材库全量映射.json` | 导出 `url -> name` 全量映射 |
| `xygg.py names --filter 关键词` | 素材库查重 |
| `xygg.py upload FILE... --dir D --rename A=B` | 上传图片（自动跳过同名） |
| `xygg.py products` / `info ID` | 列商品 / 查详情 |
| `xygg.py make-config ...` / `add` / `verify` | 生成配置 / 建品 / 核验 |
| `xygg.py edit-intro` / `del` | 补图修订 / 删重复 |

全局参数：`--token`、`--refresh-token`。

## 资源

- `scripts/xygg.py` — 通用 CLI，覆盖 token 读取（环境变量/参数/缓存）、上传、建品、核验、修订。
- `references/api_reference.md` — 接口、认证、payload 字段、分类树、已知限制。
- `references/rules.md` — 用户原始规则、4 种命名模式、分组排序、分类决策树、关键坑与核验清单。
- `references/history.md` — 已完成批次、商品 ID、清单状态、遗留待办、历史脚本。
