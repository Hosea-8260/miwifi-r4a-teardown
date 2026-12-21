# 小米路由器R4A会不会偷看你的流量：四块积木都在，管道是空的

> **English**: Can a Xiaomi MiWiFi R4A (ROM 2.28.38) transparently forward LAN HTTP/HTTPS traffic? A read-only capability audit: kernel HTTP-identify modules are loaded, the 443→8443 transparent-redirect rule is installed but its ipset is empty and nothing listens on 8443. At capture time: no forwarding. The risk is an existing empty pipeline, not a missing one.

**一句话**：网上关于"路由器会不会偷流量"永远吵成两派。我们不去猜动机，只做一件事——**把这台机器上"能不能做到"的条件逐条查一遍**，然后看它现在做没做。

- 对象：小米路由器R4A，ROM 2.28.38，内核3.10.14
- 取证方式：全部只读命令（`lsmod` / `iptables -t nat -S` / `ipset -L` / `netstat` / `ps`）
- **没有**抓任何包、**没有**新增任何规则、**没有**采集任何实际流量内容

---

## 1. 前提：争论之前，先看"条件齐没齐"

"能偷看"需要同时满足两件事：**有工具**，且**工具接上了电**。这两件事都可以查：内核模块加载没有、抓包二进制在不在、重定向规则有没有、名单里有没有人、接收端有没有监听。

我们把这五项拆成四块"积木"逐个看。

---

## 2. 过程与结果：四块积木

### 积木1：内核里已经在做HTTP识别

```
$ lsmod | grep -E 'http|proxy'
http_url_plus          15773  0
http_content_type_mark   5633  0
http_identify           4534  0
http_info               5946  0
nf_tcp_proxy           35327  4  http_url_plus,http_content_type_mark,http_identify,http_info
nf_conn_ext_http        5719  5  …
```

`nf_tcp_proxy`被4个模块引用、`nf_conn_ext_http`被5个引用——**说明它们不是摆设，是真的挂在连接跟踪链路上**。也就是说："看每条HTTP请求的URL和内容类型"这件事，内核已经在做。

### 积木2：抓包工具原生存在

```
$ ls /usr/lib/libpcap*
/usr/lib/libpcap.so
/usr/lib/libpcap.so.1.1
/usr/lib/libpcap.so.1.1.1
$ which tcpdump
/usr/sbin/tcpdump        （真实存在，非软链占位）
```

`tcpdump`+`libpcap`都没被裁掉。这意味着全量落盘在技术上只差一条命令。

### 积木3：透明重定向的管道已经铺好——但现在是空的

`iptables -t nat -S`实测：

```
-A PREROUTING -i br-lan -p tcp --dport 443 -m set --match-set tquery_s dst -j REDIRECT --to-ports 8443
```

翻译：**从LAN侧进来的、目标命中`tquery_s`这个IP集合的443流量，被透明重定向到本机8443端口。**

再看集合和监听状态：

```
$ ipset -L tquery_s
Name: tquery_s   Type: hash:ip   maxelem 65536
Members:            ← 空，0条

$ netstat -ltn | grep 8443
（无输出）           ← 8443没有任何进程在监听
```

**三条合起来看**：规则在（iptables里躺着）；"要劫持谁"的名单是空的（0条）；接收端没起（8443无人监听）。
**所以此刻它没有在转发你的流量。** 但只要名单被灌进目标IP、8443起一个接收端，它立刻开始工作——而用户界面不会有任何变化。

`tquery`这个名字本身也透露了设计意图：t=transparent，query=记录查询。

### 积木4：外发通道现成

- `StatPoints`常驻，每小时必传一次（见本仓库第04篇）；
- busybox自带`nc`和`wget`，不需要装东西；
- `tbusd`绑在`0.0.0.0:784`，可往局域网子设备发文件。

---

## 3. 结论：能力面成立，当前状态干净

| 问题 | 答案 | 依据 |
|---|---|---|
| 内核能否识别HTTP URL？ | 能，且已开启 | `http_url_plus`等已加载并被`nf_tcp_proxy`引用 |
| 有没有全量抓包能力？ | 有 | `tcpdump`、`libpcap`原生存在 |
| 有没有透明的入口？ | 有，但名单空、接收端没起 | iptables规则 + `ipset 0条` + 8443无监听 |
| 有没有把数据送出去的路？ | 有 | StatPoints、nc/wget、tbus |
| **现在有没有在转发？** | **没有** | 上面三处全部为"空/无" |

**所以恰当的说法不是"它装了后门"，而是"它具备随时开启的能力，而且开起来的成本很低、用户看不出来"。** 要不要担心，取决于你信不信那条管道永远没人去灌——这是个信任问题，不是纯技术问题。

---

## 4. 为什么"真动手了也难发现"

| 环节 | 为什么无感 |
|---|---|
| 落点 | `/etc`、`/data`、`/userdisk`是jffs2，可写且重启保留（我们实测过写入后重启仍在） |
| 自愈 | 加一个`/etc/rc.d/S99*`或一行crontab，被删了/重启了也能回来 |
| 界面 | 完全不碰UI，后台页面一字不变 |
| 进程 | busybox的`nc`/`sh`/`sleep`混在200+进程里，`ps`里不起眼 |
| 流量 | 外发只占WAN上行一小部分，混在每天最多13–14MB的OTA预下载里看不出来 |
| 日志 | 设备不记录"谁改了`/etc`"；`crash_syslog`只抓内核崩溃 |

**唯一相对能露馅的，是第3块积木**：那条重定向规则和`tquery_s`集合，是只读命令能直接看到的。

顺便说一句工程评价：**规则写好了、名单是空的、接收端没人起**——这条管道既没有进程维护，也没有任何配置说明它归谁管。它说明的不是"有人在偷看"，而是"这套系统已经没人真正在管了"；这种状态下的安全边界，只能靠运气。

---

## 5. 自己怎么查（全部只读）

```sh
# 1. 有没有人在劫持443（最关键的一条）
iptables -t nat -S | grep -i redirect
ipset -L tquery_s            # Members非空 = 有人往里灌了目标
netstat -ltn | grep 8443     # 有监听 = 接收端起来了

# 2. 有没有人在抓包
ps -w | grep -E 'tcpdump|libpcap'

# 3. 有没有多出来的自启
ls -lt /etc/rc.d/ | head
ls -l /etc/crontabs/root
ls -lt /etc/init.d/ | head

# 4. 有没有多出来的外发连接
cat /proc/net/nf_conntrack | grep -v '127.0.0.1' | awk '{print $NF}' | sort | uniq -c | sort -rn | head
```

| 现象 | 含义 |
|---|---|
| `tquery_s`有成员 + 8443有监听 | 已经在做透明代理 |
| `tquery_s`空 + 8443无监听 | 管道空转（我们这台的状态） |
| `ps`里有`tcpdump` | 有人在抓包 |
| `/etc/rc.d`出现陌生`S99*` | 有人加了自启 |

---

## 6. 建议

1. **用"能力清单"替代"有没有后门"的站队。** 后门是动机判断，能力是事实判断——后者能验证，前者只会吵。
2. **监控那条管道，比监控流量便宜。** 三条只读命令（ipsets、8443、redirect）一分钟能跑完，异常的信号非常明确。
3. **要彻底消除这套能力面，换固件。** 内核HTTP模块、`tquery_s`重定向、tcpdump、StatPoints外发通道，都是那54个自研包/配套内核模块的产物；刷OpenWrt后这套管道整体不存在（见第05篇）。
4. **别把路由器当"天然的隐私边界"。** 它本来就是转发你全部流量的设备——信任它，应该是基于"你验证过它现在干净"，而不是"我看了它官网说很安全"。

---

## 7. 边界

- **本文不给"怎么把管道填上"的步骤**——不提供灌`ipset`、起8443接收端、`tcpdump`落盘外发的任何命令组合；只列成本轮廓（改一行判断/加一条定时/起一个进程），目的是说明风险量级，不是教程。
- "当前没有转发"只代表我们这台设备、采集那一刻的状态；不代表任何固件版本在所有时间都安全。
- 未运行抓包、未添加任何规则、未采集任何流量内容；所有结论来自只读查询。
- 只代表R4A 2.28.38，不外推。

---

## 8. FAQ

**Q：小米路由器会不会偷看我的流量？**
A：就这台R4A 2.28.38而言：具备能力（内核识别、抓包工具、443重定向管道、外发通道），但采集时刻管道是空的（`tquery_s`0条、8443无监听、无tcpdump进程）。能不能、有没有，得用第5节的命令自己查，不能靠猜。

**Q：`tquery_s`是什么？**
A：一个`hash:ip`的ipset集合，被`iptables`的PREROUTING规则引用：命中它的443流量会被重定向到本机8443。名字看起来像"transparent query"。

**Q：8443端口是干什么的？**
A：规则里指定的重定向目标端口。当前没有进程监听它。有监听，就意味着有接收端被起了。

**Q：怎么判断我的路由器有没有被劫持？**
A：跑第5节四条命令，对表。尤其第一条：`tquery_s`非空且8443有监听，就是正在做透明代理。

---

## 9. 数据来源

| 证据 | 位置 |
|---|---|
| 模块加载与引用计数 | 真机`lsmod`（原始输出在中文档`15_流量转发可行性.md`） |
| iptables PREROUTING规则 | 真机`iptables -t nat -S`；快照`04_forensics/iptables_save.log`第34行 |
| `tquery_s`成员数与8443监听 | 真机`ipset -L tquery_s`、`netstat -ltn` |
| `tcpdump`/`libpcap`存在 | 固件`/usr/sbin/tcpdump`、`/usr/lib/libpcap*` |
| 可写分区重启保留 | 中文档`15`实测（`/etc`、`/userdisk`写入后重启仍在） |
| 外发通道 | 本仓库第04篇（StatPoints等通道） |
