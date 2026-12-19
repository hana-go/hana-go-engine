# NOTICE

`hana-go-engine` 是 hana-go 的引擎构建仓：脚本本身按 AGPL-3.0 发布，构建产物（`rootfs.payload`）里打包了下列上游组件。

## 上游

### HanaAgent (openhanako)

- 来源：https://github.com/liliMozi/openhanako
- 版本：1.5.118-beta
- 许可：Apache License 2.0（全文见 `licenses/HanaAgent-LICENSE.txt`；`scripts/build_rootfs.py` 默认把它打包到 payload 的 `/opt/hana-server/LICENSE-HanaAgent`）
- 用途：agent 引擎（server 树，`/opt/hana-server`）
- 义务：保留版权声明、许可文本与 NOTICE；对修改过的文件作出说明
- 本仓的修改：`node_modules` 按 linux-arm64 重装；`better-sqlite3` 换成官方 release 的 `node-v137-linux-arm64` 预编译；`.verified` 的 `versionDir` / `platformArch` 改写为目标值；不编 `node-pty`

### hana-server 的 npm 依赖

- 来源：`/opt/hana-server/node_modules`（各包目录内自带 LICENSE）
- 许可：各包各自许可（主体 MIT / Apache-2.0 / BSD / ISC）
- 需要单独留意的：`sharp` 0.35.4（Apache-2.0）随包带 `@img/sharp-libvips-linux-arm64`（libvips，LGPL-2.1-or-later，动态库；许可文本在该包目录内）

### Ubuntu base 24.04.3

- 来源：ubuntu-base arm64 rootfs（`/`）
- 许可：各软件包各自许可（随包内文件）

### Node.js 24.23.0

- 来源：https://nodejs.org （linux-arm64 官方构建，`/opt/node`）
- 许可：MIT 及随附第三方许可

### Termux proot 等原生二进制（随 APK 分发，不在本仓）

- 来源：Termux 的 `proot` 5.1.107.105（aarch64）、`libtalloc` 2.5.0、`libandroid-shmem` 0.7
- 许可：proot GPL-2.0；talloc LGPL-3.0；android-shmem BSD-3-Clause
- 义务：保留许可与来源说明；对应源码可从 Termux 上游仓库获取（GPL-2.0）；详见 `hana-go-app/tools/README.md`

### GeckoView（app 侧，不在本仓）

- 来源：Mozilla GeckoView 143（随 APK 分发，整页 `/mobile/` 渲染内核）
- 许可：MPL-2.0

## 本项目

- 名称：hana-go
- 许可：AGPL-3.0
