# 后台商品批量上传（xygg-product-upload）

WorkBuddy 技能：把农机 / 拖拉机折页图片批量上传到 `xmp.xyggyx.com/inkless` 后台并创建商品。

## 功能

- 素材库批量上传（自动跳过同名）
- 按机型分组、分类判定、轮播图与简介图排序
- 建品 + 8 项核验 + 补图 / 改字版整批替换

## 使用

在 WorkBuddy 中安装本技能后，直接发一批以机型型号命名的图片即可触发；也支持「继续下一批」「补图」等指令。详见 [SKILL.md](SKILL.md)。

## 配置

token 由用户显式提供：环境变量 `XYGG_TOKEN` 或命令行 `--token` 参数。首个命令为 `python scripts/xygg.py token` 验证 token。

## 文件结构

- `SKILL.md` — 技能主文件与工作流
- `scripts/xygg.py` — 通用 CLI（上传、建品、核验、修订）
- `references/api_reference.md` — 后台 API、认证与 payload 字段
- `references/rules.md` — 命名模式、分组排序、分类决策树
- `references/history.md` — 已完成批次与遗留事项

## 版本

v1.0.1（修复安全扫描驳回：移除浏览器本地凭据读取，token 改由用户显式提供，敏感路径脱敏）
