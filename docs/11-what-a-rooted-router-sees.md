# 一台被拿下的路由器能看见什么：小米路由器R4A上的局域网HTTP抓包实测

> **English**: What a rooted Xiaomi MiWiFi R4A can see on its LAN. On a self-owned device in a lab network we streamed `tcpdump -i br-lan -A` output to a local collector and parsed Host / URL / User-Agent / DNS out of plaintext HTTP. Result: every unencrypted request line, host, path, cookie and DNS query on the LAN is readable; HTTPS exposes only host, SNI, IP, port and volume. This is a post-exploitation capability (requires root), not a factory backdoor.

**一句话**：路由器是所有流量的收费站。只要它被拿下root、又有人把`tcpdump`的内容送出去，局域网里每一行没加密的HTTP请求——访问哪个站、点了哪个路径、用什么浏览器——都能被看见。

- 测试对象：小米路由器R4A千兆版，ROM 2.28.38（量产固件自带`tcpdump`）
- 实验条件：自持设备 + 独立实验网段 + **本地模拟的目标站点**；不接入任何他人网络
- 前提：先要有root。也就是06篇里说的"这台设备已经失守"。本文写的是失守之后的下半场

---

## 1. 起因：下半场才是用户真正关心的

做完前面几篇，能确定的事是：这台路由器能上网、能上报、有很多没上锁的入口。但家里人更常问的一句是——**"那它能不能看见我在干什么？"**

这不是靠想象回答的问题。我们把它拆成一个可验证的题：

> 如果这台路由器被控制了，我在家里的电脑/手机打开银行、邮箱、购物网站，路由器那一端能留下什么？

为了不碰别人，演练用的是**自己搭的模拟站点**：一共5个目标——网银登录页、企业邮箱、电商结算页、代码托管、公司VPN登录——外加3个路由器后台接口。全部在实验网内，域名也是模拟的。

---

## 2. 过程：三块拼图

### 2.1 设备侧：抓包，然后流出去

这台量产固件里**自带`tcpdump`、`rsync`、`ab`、`iperf`**（见06篇"硬性缺陷"第7条）——正常家用路由器不会带这些。`tcpdump`与`libpcap`在固件里也都在。

在设备上做的动作很短：

```
tcpdump -i br-lan -A -l 'tcp port 80'
```

`-A`把报文按ASCII打出来，`-l`逐行输出，结果通过一个TCP连接送到实验机的接收端。`br-lan`是局域网网桥，所有LAN内终端进出的流量都经过它。

### 2.2 实验机侧：一个只读的收集端

收集端是本文附带的[`tools/collector_demo.py`](../tools/collector_demo.py)，只监听本机回环的两个端口：一个接tcpdump流，一个给浏览器看表。它提取四类字段：

| 字段 | 从哪儿来 |
|---|---|
| 方法 + 路径 | HTTP请求行`GET /path HTTP/1.1` |
| Host | `Host:`头（没有这个头，HTTP/1.0时代就靠IP，那更难看） |
| User-Agent | `User-Agent:`头 |
| DNS查询 | DNS报文里`A? domain`（或dnsmasq日志的`query[A] ...`） |

### 2.3 模拟：让"受害者"走一遍

- 5个站点按普通浏览节奏访问（模拟浏览器UA，依次经过登录、收件箱、结算等路径）；
- 期间**再从另一台机器登录路由器后台**，调用3个接口，模拟"顺便在后台点了几下"；
- 全部流量经同一个LAN网桥，进入同一个抓包流。

---

## 3. 结果：看到了什么，看不到什么

### 3.1 抓到的内容

事件文件里留存下来的DNS查询共6条，域名如下（模拟域名，真实目标已全部替换）：

```
www.icbc.com.cn      mail.company.com     vpn.company.com
shop.example.com     github.com           www.zhihu.com
```

HTTP层面，抓包文件里可以直接看到类似下面的行（真实值已替换）：

```
GET /login/ebank/password HTTP/1.1
Host: www.icbc.com.cn
User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) ...

Host: 192.168.31.1
```

**最直白的一条**：管理员在后台的请求也在这条流里。`Host: 192.168.31.1`出现多次，说明路由器后台的HTTP管理面（包括带`stok`的URL）与普通上网流量走的是同一段明文。

### 3.2 一个照妖镜：关键词打标不可靠

收集端有一个"敏感"标记，规则是关键词命中：`login / passwd / password / pay / checkout / ebank / owa / admin / mail / vpn`。结果：

| 域名 | 是否被标 |
|---|---|
| `mail.company.com` | 是（命中`mail`/`company`） |
| `vpn.company.com` | 是 |
| `www.icbc.com.cn` | **否**——工商银行的域名里没有一个词在表里 |

这条小结很重要：**能看见是能力，"看出什么要紧"是判断。** 词表可以帮你扫一眼，但真能定性的还是原文。

### 3.3 能看见与看不见

| 流量类型 | 路由器能看见 | 路由器看不见 |
|---|---|---|
| **HTTP** | 方法、Host、完整路径、Cookie明文、UA、正文 | — |
| **HTTPS** | 服务器IP/端口、**域名（SNI）**、DNS查询、时间与流量大小 | 路径、正文、Cookie |
| **DNS** | 查了哪些域名（明文UDP/53） | 配了DoH就看不到查询名 |
| **加密隧道（VPN）** | 连了哪个VPN、连了多久、流量多大 | 隧道内的一切 |

这一节的每一条都是协议事实；本次实测只覆盖HTTP与DNS这两条明文路径，HTTPS与VPN列的是"协议上"的边界，不是本轮的抓包结果。

### 3.4 另一条线：不仅能看，还能改

同一次实验中还验证了另一件事：用`mount --bind`把只读分区上的一个页面模板盖掉——

| 项目 | 替换前 | 替换后 |
|---|---|---|
| 页面响应长度 | 26KB | 237字节 |
| URL / 状态码 | — | 不变（200） |
| 用户能否察觉 | — | 不能，刷新即生效 |

这件事在07篇里已经详细写过。放这里只是为了说明：**拿到root之后，"看"和"改"是一体的**——被抓包的人看到的是一个正常的后台，而那个后台的内容已经在root手里被换过了。

---

## 4. 建议

1. **在不可信的路由器下，别登敏感站点。** 租的房子、酒店、朋友家、二手路由器——先用手机热点或自己的VPN再开银行/邮箱。
2. **HTTPS全站 + HSTS是底线。** 它挡不住域名泄露，但能挡住路径与正文。没有HTTPS的站，在HTTP时代就是裸奔。
3. **自己看有没有被挂`tcpdump`。** 在设备shell里：
   ```sh
   ps | grep -E 'tcpdump|libpcap'
   cat /proc/net/tcp | head -20
   ```
   量产固件本来不该有`tcpdump`；发现有人起它，先断网再说。
4. **后台只在可信网络里用。** 管理面的`stok`在URL里、且全程HTTP，被同网段看到就等于会话被拿走。
5. **要彻底：换固件。** 这54个自研包里的"能力面"，刷OpenWrt之后一起消失。

---

## 5. 边界与免责

- 本轮全部操作发生在**本人合法持有的设备**与**自己搭建的实验网络**内；目标站点是本地模拟的，不存在对真实银行/企业的访问。
- 本文**不提供**任何获取root的方法；文中提到的注入链路是已公开、已修复的历史漏洞（CVE-2023-26319，2023-08），复现步骤见03篇。
- 本文不主张这是"出厂后门"。这是**拿到root之后**的能力；任何被拿下的Linux路由器都成立。是否"没root也能看"，见09篇那四个未鉴权入口——那是另一个问题。
- 附带的收集端只监听回环地址、不回传、不发起连接，仅用于解析你自己提供的抓包文本。

---

## 6. FAQ

**Q：这算后门吗？**
A：不算。后门通常指"不需要权限就能进"的通道。我们在06篇翻过全固件，没有SSH/telnet/隐藏账号/硬编码密钥。这里说的"能看见"需要先拿到root，属于失守后的后果。

**Q：我开了HTTPS，它还能看见我上什么网吗？**
A：能看见**域名（SNI）**、服务器IP、连接时间与流量大小；看不到路径和内容。除非你同时用了DoH/DoT，否则连你查的DNS都是明文。

**Q：路由器怎么知道我在看哪个网页？**
A：三条来源：DNS解析、HTTP的Host头、HTTPS的SNI。只要这三者之一是明文，域名就漏了。

**Q：普通用户怎么做能少漏点？**
A：优先HTTPS站点；在不可信网关下开VPN；别把路由器管理面暴露在别人能碰到的网络里。最省事的是：**别用一台来源不明的路由器当你的网关。**

---

## 7. 数据来源

| 证据 | 位置 |
|---|---|
| `tcpdump`、`libpcap`在固件内 | 固件解包清单；06篇缺陷第7条 |
| `br-lan`抓包流 | 设备侧实验记录（自持设备） |
| DNS记录6条 | 本次演练的`events.jsonl`（域名已脱敏） |
| `Host: 192.168.31.1`出现 | 抓包文本`cap_http.txt` |
| 关键词打标与漏标 | `collector_demo.py`的`RISK_KEYS`与事件文件对照 |
| `mount --bind`页面替换数据 | 07篇第3.5节实测 |
| 收集端工具 | [`tools/collector_demo.py`](../tools/collector_demo.py) |
