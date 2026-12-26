# Ellinden

> **Pre-alpha。** agent 層已經可以完整運作：HTTP／MCP、signed Git 授權、可安全重試的寫入、來源資訊，以及會回收無法到達資料的短命分支，metadata 可存在 SQLite 或 Postgres。可照著[本機 container quickstart](docs/quickstart.md) 試用[最新的預覽版](https://github.com/hungchenhsu/ellinden/releases)。請不要存放無法重建的資料：部署還不能搬到新的儲存格式（[路線圖](ROADMAP.md)，英文）。

[English](README.md)

Ellinden 是開源、以 agent 為主要使用者的 git repo 管理層。agent 透過 API 和 MCP server 就能建立 repo、不 checkout 就寫入變更，並使用用完會自動清理的短命分支。原生 git 照常可用。儲存交給可替換的開源 git 儲存引擎，第一個是 [Enroute](https://github.com/enroute-sh/enroute)。

## 在本機試用

需要 Docker Engine 28+ 與 Compose v2：

```sh
curl -fLO https://github.com/hungchenhsu/ellinden/releases/download/v0.1.0-pre-alpha.1/ellinden-0.1.0-pre-alpha.1-compose.yaml
export COMPOSE_FILE=ellinden-0.1.0-pre-alpha.1-compose.yaml
docker compose up -d --wait
docker compose exec ellinden ellinden admin connect
```

最後一個指令會印出 token，以及把 Ellinden 加進 Claude Code 或 Codex 的指令。接著就能請 agent 建立 repo 並 commit；不需要註冊帳號，也不用 checkout，原生 git 可以 clone 結果。其他 client、匯入現有 repo，以及用完會自動清理的分支，請見 [Quickstart](docs/quickstart.md)（英文）。只有 API 與 Git 會發布到主機的 loopback port。Compose 檔以 digest 指定已發布的 image，驗證方法寫在 [release notes](https://github.com/hungchenhsu/ellinden/releases)（英文）。也可以[從原始碼建置](docs/quickstart.md#build-from-source)。

已經在用程式碼託管平台了嗎？請見[如何將 agent 的 commit 交給 Gitea 供人審查](docs/gitea-handoff.md)。

## agent 能做什麼

- **一個指令就能連上。** agent 只會看到自己的 token 能用的工具。
- **只改檔案的一部分。** 只要送出要替換的內容，不必重送整個檔案。回應會附上修改前後的檔案大小，檔案被截斷時一看就知道。
- **不 checkout 就能合併。** 衝突會以資料的形式傳回，agent 可以在下一次呼叫解決，也可以先試跑、看結果再合併。
- **推錯了救得回來。** agent 不能改寫或刪除預設分支。其他分支被 push 改寫或刪除時，舊的 commit 最多保留七天，可以還原。
- **直接讀歷史。** 不用 clone 就能列出 commit，也能只看某個檔案或目錄。
- **可以放心重試。** 用同一個 key 重送寫入，不會寫進兩次。
- **實驗完不留垃圾。** 短命分支到期就會刪除，並回收儲存空間。

所有操作見 [API 說明](docs/api/operations.md)（英文）。

## 為什麼需要 Ellinden

agent 建立 repo、分支和 commit 的速度，超過 git 託管服務當初的設計。現有的開源 server 分成兩類，各自只滿足大量 agent 的部分需求：

- **程式碼託管平台**，例如 Gitea、Forgejo、GitLab：有建立 commit 的 API 和認證機制，Gitea 和 GitLab 也有 MCP server，GitLab 另有 service account。但它們都把每個 repo 以 git 格式存在 server 的磁碟上。
- **物件儲存引擎**，例如 Enroute 和 walgit：擴展性比較好，但認證、租戶和政策都留給架在上面的應用程式處理。

一些早期以 agent 為主的專案補上了部分缺口，例如 agent 帳號或會過期的 repo，但每一個都綁定單一種儲存設計。

Ellinden 就是給大量 agent 用的那一層應用程式，架在可以替換的儲存引擎上，提供：

- 租戶隔離
- 區分人和 agent 的身分
- 會回收儲存空間的短命分支
- agent 用的 API 與 MCP server
- 來源資訊
- 合併政策

以衍生資料為基礎、在 server 端完成的歷史查詢排在階段 2，在合併政策之後。Mononoke 和 gitai 已經公開這項能力，但各自綁定自己的儲存設計；Mononoke 自稱仍在開發中。

細節與來源見 [docs/comparison.md](docs/comparison.md)（英文，資料截至 2026 年 12 月）。

## 目標

- **以 agent 為主的 API。** 透過 API 和 MCP 建立 repo、寫入變更、讀取歷史，不用 checkout。
- **相容 git。** 原生 `git` 可以執行 `clone`、`fetch`、`push`。後端是 Enroute 時，需要 Git 2.50 以上。
- **能安全承載大量 agent：**
  - 租戶隔離，以及限定範圍的短效 token
  - 區分人和 agent 的身分
  - 有存活期限（TTL）、會自動清理的短命分支
  - 可安全重試（idempotent）的寫入與結構化錯誤
  - 不受語系影響的機器輸出
- **可替換的儲存。** 儲存引擎都接在同一個介面後面，第一個是 Enroute。
- **可自架。** 同一套軟體可以跑成多租戶託管服務，也可以由你自己維運單租戶部署。

## 路線圖

1. **Agent 層。** 租戶與 token、API 與 MCP server、不 checkout 的 changeset、短命分支，以及 git 存取，全部架在 Enroute 上（階段 1a，已完成）。正式環境需要的基本功能（階段 1b）接近完成，未完成的項目列在[路線圖](ROADMAP.md)（英文）。
2. **Review 與合併政策（階段 3）。** 區分人與 agent 的身分、approval 綁定到特定 commit，並提供風險分級，以及讓外部 review 工具接入的政策 hook。
3. **歷史查詢與規模化（階段 2）。** 用衍生資料索引支援 log、檔案歷史、blame 與搜尋，提供事件串流，並接上第二個儲存後端。

以上依開發順序排列，階段編號沿用原本的規劃（[ADR-0025](docs/adr/0025-order-of-work.md)，英文）。

完整 checklist 見 [ROADMAP.md](ROADMAP.md)（英文），所有設計決策見 [docs/adr](docs/adr/README.md)（英文）。

建置與驗證 workspace 的方式，見[開發指引](docs/development.md)（英文）。

## 先前研究

Ellinden 參考了這些專案的設計：

- Meta 的 [Sapling](https://github.com/facebook/sapling) 與其 server [Mononoke](https://github.com/facebook/sapling/blob/main/eden/mononoke/README.md)，特別是 Bonsai changeset 資料模型與衍生資料（derived data）。
- Google 的 Piper。
- Anthropic 的 Scion，見〈[Redesigning source control](https://www.anthropic.com/engineering/redesigning-source-control)〉（2026）。
- [Jujutsu](https://github.com/jj-vcs/jj)，特別是把衝突當成一級公民的設計。

Ellinden 不含上述任何專案的程式碼。

## 授權

repo 裡的所有內容都是 Apache-2.0（[LICENSE-APACHE](LICENSE-APACHE)），包括每個 crate 與文件；自帶授權聲明的第三方檔案除外，見 [ADR-0024](docs/adr/0024-apache-only-licensing.md)。

## 參與貢獻

歡迎貢獻，包括用 AI coding agent 寫的貢獻。每個 commit 都要有 [DCO](https://developercertificate.org/) 簽署（`git commit -s`），細節見 [CONTRIBUTING.md](CONTRIBUTING.md)（英文）。安全問題請依 [SECURITY.md](SECURITY.md)（英文）私下回報。
