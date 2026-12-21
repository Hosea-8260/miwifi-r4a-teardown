# 147个包、54个姓米：小米路由器R4A固件的包血缘与三层版本拼接

> **English**: Xiaomi MiWiFi R4A (ROM 2.28.38) package lineage — `opkg` metadata was stripped, so 147 logical packages were rebuilt from three independent signals (build paths, install layout, version banners) across 333 ELF files. Result: 72 OpenWrt / 54 Xiaomi / 14 MediaTek / 5 third-party / 2 unknown — and all networking logic sits in the 54.

**一句话**：想知道"这台路由器的代码到底是谁写的"，第一反应是`opkg list-installed`——它直接报错，因为元数据被整份裁掉了。于是我们把333个ELF翻了一遍，靠构建路径、安装布局和版本横幅，把147个包重新拼了出来。

- 对象：小米路由器R4A，ROM 2.28.38，编译日期2019-02-22
- 方法：全量ELT扫描 + Lua解密常量 + UCI配置引用，数据全部来自固件本身
- 性质：**工程判定**，不是厂商声明；存疑项单列，不混进统计

---

## 1. 起因：想列个清单，结果`opkg`报错

| 想当然的做法 | 实际情况 |
|---|---|
| `opkg list-installed` | 报错。`usr/lib/opkg/`整个目录不存在 |
| 看`etc/openwrt_version` | 不存在 |
| 看`etc/opkg/*.conf` | 只有一个`opkg.conf`，源指向`downloads.openwrt.org`的`attitude_adjustment/12.09/ramips/mt7621/packages`（**连mt7621的目录都是错的，官方12.09根本没有这个target**） |
| 看`etc/config/*` | 50个文件、682个option，是运行时状态，对不上组件 |

厂商把"装过什么"的记录扔得很干净。但二进制不会说谎——**编译时留下的路径、文件的安装位置、版本字符串，都还嵌在里面**。我们不想靠猜，就定了三条互不依赖的信号，单独看各自都残缺，交叉起来才能定案。

---

## 2. 过程：三种信号，两种口径

**先定"什么算一个包"**：一个可独立升级/独立授权的软件组件 = 1个包。内核模块按子系统归组——否则84个`.ko`能凑出84个"包"，数字会失真（`mt7603e`算1个，65个netfilter/QoS模块算1组）。

**第一种信号：构建路径**（最硬，但最少）

| 命中特征 | 333个ELF中命中 | 说明 |
|---|---|---|
| 完整`build_dir/target-.../<包名>/` | **仅4个** | 小米在strip时把绝大多数路径抹了，只剩`himan`、`ubus-2014-07-03`、`uci-2014-04-11.1`、`libubox-2014-03-18` |
| `/home/jenkins/romdaily/...` | **33个** | 小米CI机器的绝对路径，最明确的"小米编译"证据 |
| 含`xiaomi`/`miwifi`/`xiaoqiang` | **68个** | 含被小米改过的OpenWrt组件 |
| 含`mediatek`/`mt76`/`ralink`/`MT7621` | **11个** | 芯片层 |
| 含`openwrt`/`uci`/`ubus`/`luci` | **70个** | 底座框架 |

> 这几类**会重叠**：`mt76x2e.ko`同时带MediaTek与小米工具链路径，`uci`同时带`openwrt`与`xiaoqiang`。所以最后归属按"这段代码的作者"判，而不是按"谁编译的"。

**第二种信号：安装布局**——`/usr/lib/lua/<模块>`、`/usr/lib/pppd/2.4.5`、`/usr/lib/xtables`、`/etc/Wireless/<芯片>`这些标准位置对应哪个上游包，基本是一一对应的。

**第三种信号：版本横幅与符号**——`libthrift-0.9.1.so`、`sysstat version`、`ApacheBench`、`Wireless-Tools`、`IP ACCOUNT version`……这些字符串不会撒谎，也不会被strip掉。

---

## 3. 结果：147个包，四个箱子

| 归属 | 数量 | 占比 | 干什么的 |
|---|---|---|---|
| OpenWrt生态（框架+上游库） | **72** | 49.0% | 路由器该有的底座：busybox、uci、ubus、netifd、dnsmasq、ppp、iptables、LuCI、lua…… |
| 小米自研（含被小米改写的第三方） | **54** | 36.7% | 所有对外联网、改流量、装东西的逻辑 |
| 联发科（MTK SDK/芯片层） | **14** | 9.5% | 内核、无线驱动、`hw_nat`、`ip_account`、出厂校准、寄存器工具 |
| 小米额外引入的第三方库 | **5** | 3.4% | boost 1.54（9个库）、Apache Thrift 0.9.1（4个库）、glog、gflags、mosquitto（静态链进messagingagent） |
| 无法判定 | **2** | 1.4% | `swresetd`（3.6KB，无可识别字符串）、`format2domain`等 |

**54个自研包内部再分四组**：

| 组 | 数量 | 代表 |
|---|---|---|
| Web/管理面 | 8 | `sysapihttpd`（nginx改写）、`sysapi`、`smartcontroller`、`datacenter`、xiaoqiang Lua框架、Web前端、`miqos`、init/rc脚本组 |
| 云通道/遥测 | 13 | `messagingagent`+`mald`、`matool`、`thrifttunnel`、`StatPoints`、`quark`/`quarkd`、`tbus`、`otapredownload`、`rmonitor`、`ntpsetclock` |
| 流量/HTTP干预 | 12 | `trafficd`、`netapi`、`http_dpi`、`himan`、`hiapk2`、`apk_query`、`tquery`、`web_filter_record`、小米内核模块组（21个`.ko`）、`libhihttpparser` |
| 插件/工具箱 | 21 | `plugincenter`、`installplugin`、`pluginControllor`、`libpackagesign`、`xqbc`、`wrsst`、`acsc`、`miio_notify`、`mkxqimage`、`xqcrypto`、`netspeed`、`wifishare.sh`、`smartvpn.sh` |

**文件级分布**（用来交叉验证）：

| 类型 | 数量 | 小米特征 | MTK特征 | OpenWrt特征 |
|---|---|---|---|---|
| ELF可执行/库 | 333 | 68 | 11 | 70 |
| 内核模块`.ko` | 84 | 21（HTTP/NAT改写、流量、崩溃） | 7 | 其余内核自带 |
| Lua | 210 | 约150 | — | 约60 |
| Shell脚本 | 138 | 约110 | — | 约28 |
| UCI配置 | 50个文件/682个option | 30个文件 | 6个 | 8个 |

另有362个0字节文件，全是`bin/ash`、`bin/ls`这类busybox applet的软链，不重复计包。

---

## 4. 一个反转：数量上OpenWrt最多，权力上小米最大

- **数量**：OpenWrt 49.0% > 小米 36.7% > MTK 9.5%。
- **权力**：**所有"会自己做事"的代码——主动联网、改你的HTTP流量、装插件、拉云端规则——100%在那54个包里。**OpenWrt的72个包是被调用的工具，MTK的14个包只跟硬件打交道。

这也解释了一个常见建议为什么成立：换OpenWrt固件，你换掉的不是147个包里的每一行，而是**那54个包的入口**。刷干净以后，这54个包带来的20条出网通道、26个监听端口中的绝大多数、`vas`用配置文本换开关动作的机制，都不再存在。

---

## 5. 版本是怎么拼出来的：三层对不上

| 层 | 证据 | 年代 |
|---|---|---|
| 包源 | `etc/opkg.conf` → `attitude_adjustment/12.09/ramips/mt7621` | **2012**（OpenWrt AA 12.09） |
| 核心框架 | `ubus-2014-07-03`、`uci-2014-04-11.1`、`libubox-2014-03-18` | **2014**（Barrier Breaker 14.07） |
| 内核 | `linux-3.10.14`（MT7621 SDK） | **2014年**，早已EOL |
| 基础工具 | `busybox 1.19.4` | **2011** |
| 加密库 | OpenSSL 1.0.0、mbedtls 1.3.16 | 2010s早期 |
| 最后一编 | 2019-02-22，工具链`target-mipsel-xiaomi-linux-uclibc` | **2019** |

**结论**：厂商拿MTK的OpenWrt 12.09 SDK打底，中间把一部分组件升到14.07，2019年用自研工具链整包重编。**32位MIPS + EOL内核 + 2012年的用户态框架，撑到2026年还在卖。**

注意一个容易误判的点：**所有OpenWrt包都被小米重新编译过**，=部分还被改了源码（`netifd`、`dnsmasq --user=root`、`miniupnpd`、`wpad`、`iwinfo`、`fw3`）。准确说法是"代码是OpenWrt的，编译和部分补丁是小米的"。

---

## 6. 这套方法能直接搬去审别的固件

1. **别信`opkg`**：厂商动过手脚的第一个痕迹，往往就是元数据被裁。裁掉之后文件仍在，路径不会消失。
2. **先扫字符串，别先反编译**：`build_dir`、CI路径（`jenkins`/`romdaily`）、工具链名，是成本最低的身份证据。
3. **安装布局是第二证据源**：`/usr/lib/pppd/2.4.5`这种带版本号的路径，比任何文件名都可靠。
4. **口径先讲清**：内核模块归组、软链不计、第三方库单列——否则"147"这个数字会被注水到三四百。
5. **存疑就写存疑**：`swresetd`全被strip，我们把它放在"无法判定"，不猜。

---

## 7. FAQ

**Q：R4A基于哪个OpenWrt版本？**
A：三层拼的。`opkg.conf`指向12.09（AA，2012），`ubus`/`uci`/`libubox`是2014年7月/4月/3月（14.07），内核3.10.14是2014年的；整包2019-02-22重编。

**Q：为什么`opkg list-installed`不能用？**
A：`usr/lib/opkg/`、`etc/openwrt_version`都不存在，元数据被裁了。只能用三信号交叉重建。

**Q：小米自研的54个包里都有什么？**
A：8个管理面 + 13个云通道 + 12个流量干预 + 21个插件工具。详见第3节表格。

**Q：这能说明固件不安全吗？**
A：不能直接这么推。它说明的是**代码归属与年代**；安全性问题要看具体机制（见本仓库01、04、07、08）。

**Q：147个包这个数字能用在别的型号上吗？**
A：不能。只代表R4A的2.28.38，别的型号别的版本包数必然不同，但方法可以直接用。

---

## 8. 边界

- 归属判断依据是构建路径、版本串、符号和安装布局的**工程判定**，非厂商官方清单。
- 个别组件（`swresetd`、`format2domain`）字符串被完整strip，无法判定，已列入存疑。
- 跨引用统计（如"某键零引用"）受Fate/Z加密Lua影响，只能理解为**上限估计**，不是精确值。
- 未做二进制级CVE比对：年代久≠存在某个具体CVE，两回事。

## 9. 数据来源

| 证据 | 位置 |
|---|---|
| 147包完整清单与证据路径 | 中文档`09_包清单与归属.md` |
| 333个ELF的全量扫描结果 | `07_audit_evidence/pkg_recon.txt`、`pkg_detail.txt` |
| 存疑二进制的特征串 | `07_audit_evidence/ambig.txt` |
| 版本横幅 | 各二进制字符串（`libthrift-0.9.1`、`busybox v1.19.4`等） |
| `opkg.conf`原文 | 固件`etc/opkg.conf` |
