# 后台 API 参考（xmp.xyggyx.com）

所有接口前缀 `https://xmp.xyggyx.com/inkless`。后台是 Vue SPA，商品列表页路由为
`https://xmp.xyggyx.com/inkless/#/product/companyproduct`。

## 认证

- 请求头 `token: <32位hex>`，附带 `version: 1.0.0`、`User-Agent: Mozilla/5.0`。
- token 由用户显式提供，支持三种方式（任选其一）：
  1. 环境变量 `XYGG_TOKEN`（推荐，避免明文出现在命令行）；
  2. 命令行参数 `--token <32位hex>`；
  3. 本地缓存 `~/.workbuddy/.xygg_token_cache.json`（脚本自动维护）。
- `scripts/xygg.py` 的 `resolve_token()` 会读取上述来源并逐个验证，
  选 `code==1` 且 `data.count` 最大的有效 token。
- token 失效时：用 `XYGG_TOKEN=<新token>` 或 `--token <新token>` 显式传入；
  也可用 `--refresh-token` 忽略缓存重新读取环境变量。

## 接口清单

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/file/lists?page_no=1&page_size=100` | 素材库列表，`data.lists[]` 含 `id / name / uri / cid`，`data.count` 总数 |
| POST | `/upload/image` | multipart 上传，字段 `cid=0`、`file=<二进制>`；返回 `data.uri` |
| GET | `/Companyproducttab/lists` | 商品分类树，含 `id / pid / name / level`；**POST 会 404** |
| GET | `/Companyproduct/lists?page_no=1&page_size=100&name=<可选>` | 商品列表 |
| POST | `/Companyproduct/info` body `{"id": 40}` | 商品详情（**必须 POST**） |
| POST | `/Companyproduct/add` | 新建商品 |
| POST | `/Companyproduct/edit` | 编辑（**必须带 `id` 与全部字段**，缺失字段会被清空） |
| POST | `/Companyproduct/del` body `{"id": 47}` | 删除商品 |
| GET | `/files/lists` | 公司文件管理（另一套接口，非素材库弹窗所用，勿混淆） |

上传 multipart 要点：`Content-Type: multipart/form-data; boundary=...`，
part `file` 的 `filename` 决定素材库里的文件名，因此**改名必须复制文件到新文件名再上传**，
不能只改 URL。part 的 `Content-Type` 用 `image/png` 或 `image/jpeg`。

## 商品 add / edit payload

```json
{
  "name": "LZ2604",
  "tab_id": 15,
  "stock": 99,
  "product_type": "virtual",
  "price": "0.00",
  "spec_type": 0,
  "image": "<OSS URL>",
  "images": ["<OSS URL>"],
  "introduce": "<p><img src=\"...\" alt=\"...\"></p>...",
  "detail": "<与 introduce 完全相同>",
  "video_id": 0,
  "files": [],
  "status": 1
}
```

- `image` 与 `images[0]` 为轮播主图；`images` 一般只放 1 张。
- `introduce` / `detail` 是 WangEditor HTML 片段，用 `<p><img src="..."></p>` 逐张排列；
  **两字段必须一致**，否则小程序端简介与详情显示不同。
- `status: 1` 上架；`stock: 99` 是用户固定要求；`product_type: virtual`、`price: 0.00` 沿用已有商品。
- `edit` 前先 `info` 取回全部字段再整体提交，只传部分字段会丢失数据。

## 分类树（tab_id）

一级类目（level=1，**无二级子类**）：`11 L系列轮式拖拉机`、`16 M/S系列轮式拖拉机`、
`19 收获机系列`、`20 农机具`。
二级类目（level=2）：

| id | 名称 | 父级 |
|---|---|---|
| 12 | 混合动力 | L系列轮式拖拉机 |
| 13 | 无级变速 | L系列轮式拖拉机 |
| 14 | 动力换挡/换向 | L系列轮式拖拉机 |
| 15 | L系列机械换挡 | L系列轮式拖拉机 |
| 17 | 动力换向 | M/S系列轮式拖拉机 |
| 18 | M/S系列机械换挡 | M/S系列轮式拖拉机 |

一级类目 19 / 20 已验证可直接挂在 `tab_id`，后台接受且前台正常显示。
脚本 `add` 自动识别 level=1 并启用「试建一组 → info 验证 tab_id → 再批量」保护。

## 已知限制 / 历史坑

- 浏览器自动化路线（点击编辑器图片按钮、Ctrl+C 复制 URL、系统级 Ctrl+V、原生文件对话框）
  在本站点全部不稳定或失效，**不要回退到浏览器点击方案**。
- OSS 桶 `xyggmp.oss-cn-beijing.aliyuncs.com` 列举接口返回 403，无法绕过 API 直接列文件。
- `/file/lists` 的 `uri` 是完整 OSS URL，直接建立 `url -> name` 映射即可，无需抓页面 DOM。
- 偶发代理 502：`add` 带「已存在则 SKIP」保护，重跑安全，不会产生重复商品。
