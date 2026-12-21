# 小米路由器R4A的20条出网通道：界面上找不到一个开关，cron里却写得明明白白

> **English**: Xiaomi MiWiFi R4A (ROM 2.28.38) telemetry map — 20 outbound channels rebuilt from cron entries, binary strings and UCI defaults. What leaves the router, how often, and which lines actually stop it.

**一句话**：官方后台没有一个"数据上报"开关，但设备自己排了16条定时任务、常驻着一条MQTT长连接，把设备序列号、每10分钟流量、开了哪些功能、命中了哪些域名，按小时送出去。

- 测试对象：小米路由器R4A（MT7621），ROM 2.28.38，内核Linux 3.10.14
- 采集条件：WAN口未接外网。所以文中"有代码·无出网"= 代码路径完整、默认开关打开、只是没插网线；插上网线立刻生效
- 口径提醒：所有"频率"来自脚本常量（`SLEEP_TIME`、`MAX_COUNT`、cron字段）与二进制循环，**不是抓包统计**

---

## 1. 起因：想关，但找不到开关

系统状态页上只有六项：升级检测、手动升级、上传日志、恢复出厂设置、备份与恢复、时间设置。没有"遥测"、没有"隐私"、没有"数据采集"。

既然界面不给开关，那就换个问法——**不看它让不让我关，看它自己会做什么**。方法很土，但够硬：把设备上的三条线索拼在一起。

| 线索 | 看什么 | 在固件里的位置 |
|---|---|---|
| 定时器 | 谁在什么时间被叫起来 | `etc/crontabs/root` + 开机时追加的`cron_fixup` |
| 端点 | 被叫起来的程序往哪发、带什么字段 | 二进制的字符串常量、Lua解密常量 |
| 默认值 | 出厂时它是开还是关 | `etc/config/*`、`etc/rc.d/S*` |

三条对上了才算一条通道，对不上的一律不写进表里。

---

## 2. 20条通道一页账

| # | 通道 | 方向 | 端点 | 频率 | 默认 | 状态 |
|---|---|---|---|---|---|---|
| C1 | MQTT云通道 `messagingagent` | 双向长连接 | `39.102.218.150:1886` | 常驻 + 事件 | 开机即连 | 有代码·无出网 |
| C2 | 遥测上报 `StatPoints` | 上行 | `http://<API>/action/v2/c/<channel>` | **每小时**；日志超8KB立即 | 开机即跑 | 有代码·无出网 |
| C3 | 速率上报 `quarkd`+`qactive.sh` | 上行 | `<API>/track/router/api/` | 每小时攒1条，**每天**发1次 | 开机即跑 | 有代码·无出网 |
| C4 | 拨号/时延探测 `netdig.sh` | 上行 | 走ping，结果进C2 | **每天2次**（08:00、19:00） | cron静态 | 生效 |
| C5 | 端口/带宽画像 `stat_lan` | 上行 | 写日志，进C2 | **每天1次**（20:00） | cron静态 | 生效 |
| C6 | 功能使用画像 `points_sysset_pro.lua` | 上行 | 写日志，进C2 | **每天1次**（23:45） | cron静态 | 生效 |
| C7 | 网址库下发 `web_filter_record` | 下行 | `matool → /dsal/host_list` | 启动 + **每周三05:00**重启拉取 | 开机即跑 | 有代码·无出网 |
| C8 | 规则下发 `tquery`、`apk_query` | 双向 | `/utils/union/v2/config/security` | 启动 + 定时刷新 | 开机即跑 | 有代码·无出网 |
| C9 | HTTP改写规则 `himan` | 下行 | `/utils/proxy`、`/data/himan_rule` | 启动下载，长期驻留 | 开机即跑 | 有代码·无出网 |
| C10 | 应用商店改写 `hiapk2` | 上行 | `/data/apk_download_config` | 每次APK下载 | 开机即跑 | 有代码·无出网 |
| C11 | OTA预下载 `otapredownload` | 下行 | 云端升级接口 | **每天03:00–05:59**，随机分钟，3次机会 | `otapred.enabled=1` | 有代码·无出网 |
| C12 | 日志/崩溃上传 | 上行 | `/log/crash/<id>` | 事件触发 | 开机即跑 | 待事件 |
| C13 | 恢复上报 `recovery_info_sync.sh` | 上行 | `http://api.miwifi.com/report_recovery` | 恢复流程中，最多10次 | 事件触发 | 待事件 |
| C14 | 无线体验评分 `wrsst`、`acsc` | 上行 | `/wrs/get_action`、`/wrs/get_config` | 常驻 + 事件 | 开机即跑 | 有代码·无出网 |
| C15 | 局域网设备令牌 `miio_notify` | 本地转发 | `/device/miot_get_device_tokens` | 事件触发 | 开机即跑 | 需小米子设备 |
| C16 | DNS纠错页 `rr/e` | 上行 | `/rr/e` | 每次NXDOMAIN | 云端开关 | 默认关 |
| C17 | 测速（腾讯/金山） | 双向 | `netsp.master.qq.com`、`dl.ijinshan.com` | 手动触发 | 手动 | 手动 |
| C18 | 插件/应用商店 `datacenter`、`plugincenter` | 双向 | `api.miwifi.com`、`lxcdn.dl.files.xiaomi.net` | 事件触发 | 无插件时静默 | 空转 |
| C19 | 时间同步 `ntpsetclock` | 双向 | NTP | **每15分钟** | cron静态 | 生效 |
| C20 | 休眠通道 `wifishare`、`smartvpn` | 双向 | `guest.miwifi.com:8999`、`54.85.90.122:10080` | 未启用 | `disabled=1` | 关闭 |

表里每一条的触发器都能在固件里找到原文：要么是`etc/crontabs/root`里的cron行，要么是`etc/rc.d/S*`的开机自启（或两者都有）。其中C4、C5本身不发包，它们是给C2喂料——**关掉它们只少几次探测，真正要关的是C2**。

---

## 3. 四条值得单独说的

### 3.1 C2 StatPoints：每小时的体检报告

把`/tmp/stat_points_{rom,web,privacy}.log`三份文本日志组装成JSON、gzip、带签名POST上去。端点和字段都在`usr/sbin/StatPoints`与`usr/sbin/stat_json.lua`的常量里：

```
POST&/action/v2/c/%s&_token=%s&payload=%s&%s
_nonce=%s&_token=%s&signature=%s&payload=%s
gzip /tmp/stat_points.json
```

上报字段里明明白白有`serialNumber`（取自`nvram get SN`）、`hardware`、`version`、`file_storage_percent`，以及三段日志全文。再看`stat_points_rom.log`里被各脚本`logger`写进去的键：

| 键 | 写入者 | 内容 |
|---|---|---|
| `network_traffic_10min` | trafficd | **每10分钟的上下行字节数**（抓到的真实样本是一条7位整数） |
| `reap_url_stat` | 内核/URL统计 | URL回收统计，8个计数位 |
| `kr_rule_stat`、`kr_domain_feedback2`、`kr_rule_host_feedback2` | tquery、apk_query | **命中的规则号 + 命中的域名/主机名** |
| `netdig_info` | netdig.sh | 10个站点的解析IP、CNAME、时延、丢包率 |
| `lan_port_count`、`net_mode`、`wan_proto`、`wan_bandwidth` | stat_lan | 插了几个LAN口、路由还是中继、DHCP还是PPPoE、带宽设置 |
| `guest_wifi_2g`、`usb_dau` | stat_lan | 访客WiFi开没开、USB有没有在用（`usb_dau`这个值还有个bug，见下） |
| `network_bsd` | 内核 | 各网口错误/丢弃计数，21位 |
| `crash_app` | 看门狗 | 崩过的进程名和次数 |
| `function_*` | points_sysset_pro.lua | 24个功能开关画像，见3.2 |

频率的源码常量（`usr/sbin/stat_points.cron`）：

```sh
FILE_SIZE=8      # KB，任一日志超过8KB立刻上传
SLEEP_TIME=300   # 每5分钟检查一次
MAX_COUNT=12     # 12×5分钟=60分钟，满一小时必传
sleeptm=$((${sleeptm:0:8}%300))   # 上传前再随机等0–300秒
```

**结论：每小时至少1次；后台活动多时随时追加。**

### 3.2 C6 功能画像：它知道你开了哪些功能

每天23:45跑一次，把"你用了路由器的哪些功能"写成`key=value`再搭C2的车。解出来的常量名一共24个：

```
function_appqos  function_clone  function_qos  function_upnp
function_pptp  function_l2tp  function_dmz  function_plugin
function_port_forwarding  function_wireless_access
function_wireless_access_blacklist  function_wireless_access_whitelist
function_channel_2g  function_channel_5g  function_channel_2g_signal  function_channel_5g_signal
function_hdd_hibernation  function_dhcp  function_ddns  function_zigbee
function_bandwidth
```

配套读的是：`iptables-save | grep reflection`、`/etc/init.d/miniupnpd enabled`、`uci get network.vpn.proto`、`wireless.wifi-iface.macfilter`加`maclist`（**黑白名单里的MAC列表**）、信道与功率、上下行带宽。它知道你有没有开DMZ、映射了几个端口、VPN用的PPTP还是L2TP、黑白名单里填了哪些设备、2.4G/5G各用什么信道。

**它不知道什么**：具体访问了哪些网站。那在C2的`reap_url_stat`和`kr_*_feedback`里，粒度是"域名/主机名"，不是完整URL。

**顺带说个笑话**：`stat_lan`里判断有没有插U盘的那行写的是`[ -n "dev" ]`——少了`$`，判断的是字面量字符串`dev`，恒为真。所以我们抓到的真实上传包里`usb_dau`确实是`1`，不管插没插。**它上报的数据，连它自己都不能全信。**

### 3.3 C1 MQTT：唯一一条能反向进来的

进程链：`/etc/init.d/messagingagent.sh` → `usr/bin/mald` → `usr/bin/messagingagent`。端点来自`etc/config/messaging`里的`BROKER_HOST/PORT`，凭据是`DEVICE_ID`和`CHANNEL_SECRET`，协议是mosquitto MQTT（AES-CBC + base64 + 签名）。

符号表里有`ma_identify_device`、`ma_request_device_kv`、`ma_decrypt_device_message_init/final`——**这条连接不是只发不收，它能解密云端下发的指令**。之所以单独点出来，是因为其余19条都是"本机主动发出去"，只有这一条是"外面能敲门"。

### 3.4 C11 OTA预下载：流量全靠它

`otapredownload`内有四个任务：`rom_upgrade`、`plugin_upgrade`、`system_plugin_auto_upgrade`、`ecos_upgrade`。前三个好理解，第四个值得看一眼：`ubus call trafficd hw`拿到局域网里的小米子设备列表，逐个检查升级，然后`tbus postfile <子设备IP> /tmp/eCos.img`——**它会给你的其他小米设备推固件**。

频率是每天03:00、04:00、05:00三个整点区间里的随机分钟各试一次（避开白天），有新版就把整包（R4A约13.4MB）拽到`/tmp`，校验完等你点升级。两个开关还在打架：`otapred.settings.enabled=1`说"启用"，`misc.ota_pred.download=0`说"别下"，实际以Lua里读的那个为准。**用户在界面上找不到"自动升级"这个开关，但下载每天都在进行。**

### 3.5 两处让人皱眉的写法

- **C13 恢复上报**用的是`http://`明文 + `md5(secret+nonce)`签名，`nonce`只取时间。同一个固件里StatPoints和quarkd都用了带nonce的签名方案、mtd_crash_log用HTTPS——**说明团队内部有更好的做法，这个脚本是漏网的老代码**。
- **C9 himan**每次开机把`sn`、`deviceId`、`hardware`、`rom`、`channel`五个参数直接拼进GET URL。用GET传设备身份，意味着它们会出现在沿途任何一个日志里。

---

## 4. 16条cron里，有5条在空跑

`/etc/crontabs/root`静态13条，开机时`cron_fixup`再追加3条（`otapredownload`、`quarkd`、`qactive.sh`），合计16条。其中5条的目标文件或脚本在固件里**不存在**：

| cron | 指向 | 实际 |
|---|---|---|
| `*/1 * * * * /usr/sbin/tempm` | tempm | 文件不存在 |
| `*/3 * * * * /usr/sbin/bfd -q` | bfd | 文件不存在（`# brute force protected`注释还在，防护本身没了） |
| `0 12 * * * recordscene_crontab.lua` | 该脚本 | 不存在 |
| `5 3 * * * reset_svc.sh "etm" … xunlei` | `/etc/init.d/xunlei` | 不存在 |
| `5 2 * * * crontab_record_camera.lua` | 摄像头 | 无摄像头时立即退出 |

也就是说，crond每分钟fork一次、失败一次。**它看起来很忙，但忙着报错。**代价是`/var/log/messages`被无意义条目填满，真出问题时要翻很久。

---

## 5. 想关的话，按这个顺序

| 顺序 | 动作 | 关掉什么 | 副作用 |
|---|---|---|---|
| 1 | `uci set otapred.settings.auto=0; uci set misc.ota_pred.download=0; uci commit` + 删cron的`otapredownload` | 13.4MB/次的预下载、给子设备推固件 | 不再自动预下载，仍可手动升级 |
| 2 | 删cron的`points_sysset_pro`行 | 每天一次的功能画像 | 无 |
| 3 | `/etc/init.d/stat_points stop && disable` | 遥测总闸（C2） | 小米App的"网络状态"页会空 |
| 4 | `/etc/init.d/messagingagent.sh stop && disable` | MQTT反向控制面（C1） | 小米App失联，部分云功能不可用 |
| 5 | `/etc/init.d/{himan.sh,himan2.sh,web_filter_record} disable`，三个`http_*`开关置0 | HTTP改写与网址记录 | 应用商店加速/安全提示消失 |
| 6 | 删cron的`quarkd`、`qactive.sh`，并`chmod -x /etc/init.d/cron_fixup` | 速率上报，且阻止它把↑三条重新加回来 | 无 |
| 7 | 删cron的`netdig.sh` | 每天20次对国内站点的探测 | 无 |
| 8 | `uci set vas.services.auto_upgrade=0` | 增值服务自动升级 | 无 |

**两个必须知道的坑**：

1. `cron_fixup`每次开机都会用`sed`重写`/etc/crontabs/root`，把`otapredownload`、`quarkd`、`qactive.sh`三条重新加回去。**删cron必须配合禁用`cron_fixup`，否则重启即复原。**
2. 所有改动都落在`overlay`（jffs2）里，**升级固件或恢复出厂会全部还原**。想要彻底干净，只能换固件。

---

## 6. 30秒自查

```sh
# 定时器（root shell里，下同）
crontab -l
# 遥测服务在不在跑
ps | grep -E 'StatPoints|messagingagent|quarkd' | grep -v grep
# cron_fixup是不是每次开机把任务加回来
ls -l /etc/init.d/cron_fixup
# 判断任务是不是空跑：文件存在吗
ls -l /usr/sbin/tempm /usr/sbin/bfd /usr/sbin/recordscene_crontab.lua
```

界面上也可对照：系统状态页的"上传日志"按钮调的其实是`logupload.lua`，它打包后**上传到云端**（`rmonitor`检测到内存泄漏时也会自动调），不是"导出到本地"。

---

## 7. FAQ

**Q：小米路由器到底会上传什么？**
A：最小集合是"设备是谁 + 用了什么 + 怎么用"：序列号、设备ID、型号固件、每10分钟流量、LAN口数、WAN协议、开了哪些功能（DMZ/UPnP/VPN/端口映射/黑白名单MAC）、命中规则的域名。来源是C2和C6。

**Q：多久一次？**
A：C2每小时至少1次（日志满8KB时立即追加，上传前随机等0–300秒）；C6和C5每天1次（23:45、20:00）；C11每天最多3次机会检查升级，有新版下13.4MB整包；C19每15分钟校时。

**Q：我把cron删了，为什么重启又回来了？**
A：`cron_fixup`每次开机重写crontab，把三条加回去。见第5节。

**Q：关掉之后小米App还能用吗？**
A：C2/C6关掉不影响App基本使用，但"网络状态"页会没有数据；C1关掉App会失联。按需要取舍。

**Q：这些数字是抓包统计的吗？**
A：不是。频率全部来自脚本常量与cron字段；"生效"以`/etc/config/*`出厂默认值为准，实际还受nvram和云端下发影响。我们的设备在采集时未接WAN。

---

## 8. 边界与口径

- 只代表R4A、ROM 2.28.38；不外推到其他型号或其他版本。
- "有代码·无出网"不等于"已经传了"——采集时WAN未插网线。插网即生效是代码路径给出的判断。
- 通道的"方向"按设计目的标注；C4/C5是喂料，不直接发包。
- 没做真实联网抓包验证，所以不声称"某时某刻它发了某个包"。

## 9. 数据来源

| 证据 | 位置 |
|---|---|
| 20条通道与字段原文 | 中文档`10_云端通信白皮书.md`（本仓库发布版为精简重组） |
| cron原文与`cron_fixup` | 固件`etc/crontabs/root`、`etc/init.d/cron_fixup` |
| StatPoints字符串常量 | 二进制`usr/sbin/StatPoints`、`usr/sbin/stat_json.lua` |
| 功能画像常量 | Fate/Z解密后的Lua常量（`points_sysset_pro.lua`，24个） |
| `usb_dau`恒为1 | 二进制/脚本`usr/bin/stat_lan`，真实上传包`stat_points.json.gz` |
| 开关默认值 | `etc/config/{otapred,vas,messaging,miwifi,netdig,http_*}` |
