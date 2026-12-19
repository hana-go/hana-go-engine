# 引擎构建流水线（rootfs.payload）

2026-12-19。手工流程在 arm64 真机上验证过（记录：`hana-go-core/docs/milestones/M1-shell.md` 12-19 节）；本仓脚本是这套流程的提取与去本机化，CI 还没配。

## 产出

- `rootfs-arm64.payload`：gzip tar，顶层 `ubuntu/`。App 首次启动解压到 `files/runtime`，经 PRoot 以 `-0` 当根文件系统。实测约 355.96 MB（每次构建的 mtime 不同，字节数会有几 KB 浮动；早先手工产物 355,964,878 B）。
- 放置：
  1. `hana-go-app` 的 release asset（当前 `v0.1.0-m1` 的 `rootfs-arm64.payload`，CI 的 `build-apk.yml` 会取它）
  2. 或本地放进 `hana-go-app/app/src/main/assets/runtime/rootfs.payload`（gitignore，不入库；改完先 `gradlew clean` 再打包，否则旧 payload 字节留在 zip 里会让 APK 涨到 801 MB）

## 输入

| 组件 | 版本 | 来源 / 处理 | 落点 |
|---|---|---|---|
| Ubuntu base | 24.04.3 base arm64 | `ubuntu-base-24.04.3-base-arm64.tar.gz`（清华镜像） | `/` |
| Node.js | 24.23.0 linux-arm64 | 官方 tarball（校验 `SHASUMS256.txt`） | `/opt/node` |
| Hana server | 1.5.118-beta | HanaAgent win32-x64 产物里的服务端树（`bundle/`、`lib/`、`apps/`、`desktop/`、`skills2set/`、`bootstrap.js` 等，去掉 `hana-server.exe`），`node_modules` 换 linux-arm64 | `/opt/hana-server` |
| `.verified` | — | 重写 `versionDir=/opt/hana-server`、`platformArch=linux-arm64`、`sha256`（1.5.118-beta 为 `4348a3a88efb93130b7de0c2375777288796faad189959c605b56aca6ea8b358`）；`activatedAt` 默认构建时刻（`--activated-at` 可指定），`channel=stable`、`train=0` | `/opt/hana-server/.verified` |
| LICENSE-HanaAgent | — | `licenses/HanaAgent-LICENSE.txt`（Apache-2.0 全文），脚本默认打包，`--no-hana-license` 可关 | `/opt/hana-server/LICENSE-HanaAgent` |
| resolv.conf | — | `nameserver 223.5.5.5` / `119.29.29.29`，脚本追加 | `/etc/resolv.conf` |

## 步骤

### 1. 准备 hana-server 树（linux-arm64 的 node_modules）

在服务端树目录里（Linux，或任意带 npm 的环境）：

```sh
npm ci --omit=dev --ignore-scripts --os=linux --cpu=arm64 --libc=glibc
```

- `@node-rs/jieba` 2.0.1、`sharp` 0.35.4、`@firecrawl/anydoc` 0.1.2：npm 直接装 `linux-arm64-gnu` 平台包。
- `better-sqlite3` 12.11.1：`--ignore-scripts` 下不编译，去 GitHub release 取 `better-sqlite3-v12.11.1-node-v137-linux-arm64.tar.gz`，把 `build/Release/better_sqlite3.node` 放到 `node_modules/better-sqlite3/build/Release/`（ABI 137 对应 Node 24）。
- `node-pty` 1.1.0：没有 linux 预编译，未编（server 启动不依赖它；终端类工具会受影响）。
- `@earendil-works/pi-coding-agent` 0.84.4：包内 clipboard 有 linux-arm64 件；`pi-tui` 无 linux 原生件，设计内降级。
- 注意：这棵树的 `.verified` 可能还带着原始 win-x64 值（含本机路径）；`build_rootfs.py` 会跳过它并重写，不要直接打包。

### 2. 组装 payload

```sh
python3 scripts/build_rootfs.py \
  --base raw/ubuntu-base-24.04.3-base-arm64.tar.gz \
  --node raw/node-v24.23.0-linux-arm64.tar.xz \
  --server hana-server \
  --out out/rootfs-arm64.payload \
  --version 1.5.118-beta \
  --sha256 4348a3a88efb93130b7de0c2375777288796faad189959c605b56aca6ea8b358 \
  --platform-arch linux-arm64
```

脚本做的事：

- ubuntu-base 与 Node tarball 流式拷贝：权限位、uid/gid、符号链接原样保留（在 Windows 上解包重打会把 mode 抹平、丢掉 `+x`）。
- ubuntu-base 里的硬链接（`perl5.38.2 → perl`、`uncompress → gunzip`）实体化成普通文件：Android App 进程的 toybox tar 建不了硬链接（`can't link ... Permission denied`）；硬链接目标缺失时脚本以非零退出、删掉半成品。
- Node tarball 去掉顶层目录（`node-v24.23.0-linux-arm64/`）放到 `ubuntu/opt/node`。
- `hana-server` 整棵树（所有权重写 root:root）放到 `ubuntu/opt/hana-server`：Windows 上跑时文件/目录统一 0644/0755，Linux 上跑时保留 mode 与符号链接；`hana-server.exe` 跳过；缺 `bootstrap.js` / `node_modules` 时直接报错。
- 重写 `.verified`，追加 `resolv.conf`，默认打包 `LICENSE-HanaAgent`（输入校验通过后才创建输出文件）。

### 3. 校验与隐私清理

- 关键路径应在：`ubuntu/opt/node/bin/node`、`ubuntu/opt/hana-server/bootstrap.js`、`ubuntu/opt/hana-server/node_modules/better-sqlite3/build/Release/better_sqlite3.node`。
- 隐私检查（必做，同 `hana-go-core` 的 `05-rules.md`）：payload 里不得有 `ubuntu/root/.hanako`、`ubuntu/root/OH-WorkSpace`、`ubuntu/tmp/cli-chat*`、`ubuntu/tmp/hana.log`、`ubuntu/tmp/node-compile-cache`、`ubuntu/root/probe*`、`ubuntu/root/start-hana.sh` 或任何本机路径 / 凭据。

```sh
tar -tzf out/rootfs-arm64.payload | grep -E '^ubuntu/(root/\.hanako|root/OH-WorkSpace|root/probe|root/start-hana\.sh|tmp/cli-chat|tmp/hana\.log|tmp/node-compile-cache)' # 应无输出
```

对已有 payload 做清理（不改其它 tar 头）：

```sh
python3 scripts/sanitize_payload.py in.payload out.payload --platform-arch linux-arm64
```

### 4. 发布

上传为 `hana-go-app` 的 release asset（`rootfs-arm64.payload`），再由 app CI 取用，或本地放进 assets 后 `assembleDebug`。

## 已知实测（2026-12-19，真机 BRE-AL80 / Android 12 / arm64-v8a）

- rootfs.payload 356.0 MB；带它的 debug APK 448.3 MB。
- fresh install：37 s 到 `server-info.json`（含解压、PRoot、server 冷启）；已安装二次启动 ≈17 s。
- 内存：node 进程 RSS ≈170 MB；app PSS 125 MB（含 GeckoView）。
- arm64 下 jieba / sharp / anydoc / better-sqlite3 均加载成功，对话往返成功。
- 内核没开 user namespaces（`unshare(CLONE_NEWUSER)` = EINVAL）→ bubblewrap 不可用，`exec_command` 类工具失败，其余工具正常。
- 换 payload 后 APK 涨到 801 MB 的坑：旧 payload 字节留在 zip 里，先 `gradlew clean`。

## 待做

- **CI / 每日产物**：缺 Hana server 服务端树的稳定公开来源（Hana 的 GitHub release 只有桌面安装包，目前靠本机已装 Hana 的产物）。
- x86_64 的脚本化：M0 在雷电上手工做过一遍（同一套三步，对 `--os=linux --cpu=x64`），脚本没保存；x86_64 只用于 VM 测试台。
- `node-pty` arm64 编译。
