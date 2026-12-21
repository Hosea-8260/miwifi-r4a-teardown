# 小米路由器R4A（2.28.38）设置实测：信号强度三档只差3dB，安全中心三个开关背后没有服务

> **English**: Xiaomi MiWiFi R4A (ROM 2.28.38) field notes — the Wi-Fi "signal strength" setting changes TX power by only 3dB across all three modes (17→14dBm), and the three security-center switches have no local service behind them. Measured on a real device; numbers and commands below.

**一句话**：把界面上的设置项当真之前，先确认有没有代码在读它、有没有进程在执行它、驱动里的值变没变。六个常见设置里，真正在干活的只有一个。

| 设置项 | 结果 | 依据（设备侧读数） |
|---|---|---|
| Wi-Fi信号强度（穿墙/标准/节能） | 有效，但幅度只有3dB | 驱动回读17→16→14dBm |
| 双频合一 | 开关是关的，守护进程常驻 | `bsd`无条件启动 |
| 弱信号剔除 | 不踢设备，RSSI只分桶上报 | `sta_rssi_range.sh`无踢人逻辑 |
| 安全中心三个开关 | 本地无入口、无执行器 | `/etc/init.d/securitypage`不存在 |
| 自动测速 | 空转 | init脚本被注释光 |
| 定时重启 | 死代码 | 读不存在的配置项 |

- 测试对象：小米路由器R4A（MT7621），ROM 2.28.38（构建2019-02-22）
- 测试时间：2026-12
- 数据口径：dBm取自设备驱动回读值（`iwconfig`的`Tx-Power`），不是接口返回值；结论只代表该型号该版本

---

## 0. 怎么测的

后台登录后取`stok`，调`api/xqnetwork/set_wifi_txpwr`逐档切换，等8秒无线恢复；在设备上执行只读命令`iwconfig`读`Tx-Power`。全程不改固件、不写nvram，测完恢复`txpwr=max`。

## 1. 信号强度三档：实测只差3dB

| 档位 | `txpwr` | 2.4G实测 | 5G实测 | 相对上一档 |
|---|---|---|---|---|
| 穿墙 | `max` | 17dBm | 16dBm | — |
| 标准 | `mid` | 16dBm | 15dBm | -1dB |
| 节能 | `min` | 14dBm | 13dBm | -2dB |

全程（穿墙→节能）只降**3dB**。

### 3dB是什么概念

| 说法 | 数值 | 算法/说明 |
|---|---|---|
| 发射功率 | 减半 | 10^(3/10)=2.0，节能=穿墙的50% |
| 覆盖半径 | -29%（约71%） | 10^(3/20)=1.41，半径缩到1/1.41 |
| 穿一堵砖墙 | 基本无差别 | 一堵砖墙衰减约10–15dB，3dB连半堵墙都不到 |
| 每档观感 | 几乎察觉不到 | 1dB约等于功率79%、距离89% |

**结论**：所谓"穿墙/标准/节能"是一个3dB的微调旋钮，不是信号放大器。从节能切到穿墙，穿墙能力没有质变；名字有误导性，实际用途是省一点电/少一点辐射。

### 副作用（界面没写）

每次切档都会触发一次无线重配：两个频段一起重启，并重新扫描自动信道。实测一次切换：

```
改前：2.4G ch11 / 5G ch157
改中：2.4G ch9  / 5G ch0（重扫）
改后：2.4G ch10 / 5G ch149
```

实测每次从切换开始到恢复约**8–9秒**，期间所有无线终端掉线重连。这就是"只点了一下信号强度，全家Wi-Fi断了十几秒"的原因。

## 2. 双频合一：开关是`bsd=0`，但守护进程一直在跑

- `api/xqnetwork/wifi_detail_all`返回`"bsd":0`（未开启双频合一）。
- 进程表里`bsd`常驻（实测pid 25633，RSS约1.4MB）。
- 原因是`lib/wifi/ralink_common.sh`末尾直接`bsd > /dev/null`，**无条件启动，不看任何UCI开关**。

**结论**：`bsd`（MTK的Band Steering Daemon）永远在跑；`uci`里的开关只影响它内部的策略分支（该值还被`sta_rssi_range.sh`当作上报字段`network_bsd=on/off`）。"关闭双频合一"不等于"关掉了这个进程"。

## 3. 弱信号剔除：界面上的阈值其实是"上报字段"

`wifi_detail_all`返回`"weakenable":"0"`、`"weakthreshold":"0"`。固件里真正处理RSSI的脚本是`usr/sbin/sta_rssi_range.sh`，它**不剔除任何设备**，只做统计：

```sh
# 按10dB一档，把每个已连终端的RSSI分进10个桶
if [ $rssi -gt -10 ]; then idx=0
elif [ $rssi -le -90 ]; then idx=9
else idx=$((0 - $rssi / 10)); fi
logger stat_points_none $string   # 进stat_points → 上传
```

输出形如`network_bsd=off|0|1|3|5|2|0|0|0|0|0|…`（两个频段各10桶）。

**结论**：这套代码的实际产出是"把每个终端的信号强度分布上报"，而不是"把弱信号设备踢下线"。你设的阈值进的是上报字段，不是踢人阈值。

## 4. 安全中心三个开关：本地没有入口，也没有执行器

`etc/config/security`里写着三项（默认全为0）：

```
option 'malicious_url_firewall' '0'
option 'virus_file_firewall'   '0'
option 'privacy_protection'    '0'
```

但R4A的"安全中心"页面只有三个模块：无线访问控制、修改管理密码、管理后台访问控制（见本仓库后续证据说明）。这三个防火墙开关**不在本地界面里**，只有小米App/云API能通过`XQSecurity.lua`写入；写入后它执行的下一步是：

```lua
forkExec("touch /etc/config/securitypage/enable.tag;/etc/init.d/securitypage restart")
set_vas("security_page")
```

而`/etc/init.d/securitypage`和`/etc/config/securitypage/`在固件里**都不存在**。整条链路最终只剩一句"已开启"上报给云端。

## 5. 自动测速 / 定时重启 / QoS：开关在，执行不在

| 功能 | 配置层面 | 实际执行 |
|---|---|---|
| 自动测速 | `ab.settings.enabled=1`（默认开启） | `etc/init.d/auto_speedtest`的start/on/off/stop/wan_up/set_userband全部`return 0`；`#/usr/sbin/supervisord start`、`#START=99`均被注释 |
| 定时重启 | 界面有入口 | `etc/init.d/sched_reboot`读`misc.boot.sched_boot`，而`/etc/config/misc`的boot段只有`syslog`、`checkswap`，该option不存在，永不触发 |
| QoS智能限速 | 页面显示"当前QoS服务暂未开启"、带宽`-- MB/s` | `ps`里`/usr/bin/lua /usr/sbin/miqosd hwqos`常驻（pid 4615） |

## 6. 怎么自己验证一个开关是不是真的

| 层级 | 查什么 | 本机例子 |
|---|---|---|
| ①界面 | 有没有入口 | `security`三项：没有入口 |
| ②配置 | key写在哪个文件 | `uci get wireless.wifi0.txpwr` |
| ③代码 | 谁读这个key | `ralink_common.sh` |
| ④驱动/内核 | 真实生效值 | `iwconfig`的Tx-Power：17→16→14dBm |
| ⑤进程 | 对应的daemon活不活 | `bsd`、`miqosd`常驻 |
| ⑥外发 | 有没有对应上行 | `/tmp/stat_points_*.log` |

只看①②③容易得出"功能存在"的错觉；只有④⑤能回答"真的有效吗"。

只读自查命令（在设备shell内执行）：

```sh
iwconfig | grep -i tx-power       # 驱动真实发射功率
ps -w | grep -E 'bsd|miqosd'     # 开关关着，进程是否在跑
uci get wireless.wifi0.txpwr     # 当前档位
cat /etc/config/security         # 安全中心三项（默认0）
ls /etc/init.d/securitypage      # 不存在
```

## 7. FAQ

**Q：小米路由器信号强度调到"穿墙"真的能穿墙吗？**
A：三档全程差3dB（2.4G 17→14dBm，5G 16→13dBm），发射功率约2倍、覆盖半径差约29%，穿墙能力没有质变；且每次切换会让无线中断8–9秒。

**Q：安全中心的"恶意网址防火墙/病毒文件防火墙/隐私保护"打开有效吗？**
A：在R4A（2.28.38）上后台页没有这三个开关；即使通过App/云API写入，本地`/etc/init.d/securitypage`不存在，没有执行器，只剩一条"已开启"上报。

**Q：弱信号剔除设了阈值，为什么设备没被踢下线？**
A：该固件处理RSSI的脚本只按10dB一档分10桶上报（`stat_points_none`），代码里没有踢人逻辑；阈值进的是上报字段。

**Q：为什么点一下信号强度，全家Wi-Fi断了十几秒？**
A：切档会重配无线，两个频段一起重启并重新扫描自动信道；实测每次8–9秒，信道从11/157变为10/149。

**Q：怎么判断一个设置项是不是摆设？**
A：按"界面→配置→代码→驱动/进程→外发"逐层查。配置里有key不算数，要看有没有代码读它、有没有服务执行它、驱动/进程状态是否真的变。

## 8. 复跑

```powershell
# 切档（stok从登录后地址栏取）
curl -d "txpwr=min" "http://192.168.31.1/cgi-bin/luci/;stok=<STOK>/api/xqnetwork/set_wifi_txpwr"
# 回读
curl "http://192.168.31.1/cgi-bin/luci/;stok=<STOK>/api/xqnetwork/wifi_txpwr_channel"
```

设备侧只读命令：`iwconfig`（或`iwinfo`）读实际`Tx-Power`。

## 9. 范围与边界

- 结论仅对小米路由器R4A（ROM 2.28.38，构建2019-02-22）的实测有效，不外推到其他型号或固件版本。
- 本文只做设置生效性实测，不含漏洞利用步骤；全过程为只读采集，未刷写固件、未写入nvram。

## 10. 数据来源

- 设备回读：`iwconfig`、`ps -w`、`/etc/config/*`。
- 固件脚本：`lib/wifi/ralink_common.sh`、`usr/sbin/sta_rssi_range.sh`、`usr/lib/lua/xiaoqiang/XQSecurity.lua`、`etc/init.d/auto_speedtest`、`etc/init.d/sched_reboot`、`etc/init.d/miqos`.
- 文中每个数字均为设备实际输出，不是接口自报值或推断值。
