# 小米路由器R4A的设置项是数据，不是代码：一个开关背后可以是一整条shell命令

> **English**: On Xiaomi MiWiFi R4A (ROM 2.28.38) the "on/off" values in `/etc/config/vas` are not booleans — they are full shell command strings executed when the UI switch is toggled. Switches are data, and data can be replaced by any channel that can write UCI. True behavior change stays invisible in the UI.

**一句话**：我们一直以为界面上的开关背后是一个`if`判断；打开`/etc/config/vas`才发现，`on`和`off`里存的是**一整条要执行的shell命令**。用户看到的是同一个开关，但那段命令文本可以被云端或任何能写UCI的通道换掉。

- 机型：小米路由器R4A，ROM 2.28.38
- 方法：读配置原文、解密后的Lua常量、前端实际渲染；其中页面替换一项有真机实测
- 边界：只讲机制与取证，不给替换文本或可用载荷

---

## 1. 前提：点一下开关，到底发生了什么

研究从一个小问题开始：WiFi信号强度、双频合一、定时重启这些开关，点下去后端到底改了哪个值？

顺着前端请求去查UCI配置，大部分正常——`0`和`1`。但查到`/etc/config/vas`时停住了：

```
config service 'invalid_page'
    option on  'matool --method setKV --params invalid_page_status on; /etc/init.d/http_status_stat on'
    option off 'matool --method setKV --params invalid_page_status off; /etc/init.d/http_status_stat off'
    option status 'uci get http_status_stat.settings.enabled 2>/dev/null'

config service 'auto_upgrade'
    option on  'uci set otapred.settings.auto=1; uci commit otapred'
    option off 'uci set otapred.settings.auto=0; uci commit otapred'
    option status 'uci get otapred.settings.auto 2>/dev/null'
```

**"开"不是`1`，是一条带分号的命令。"关"也是。**这不是配置，这是存进文件里的代码。

---

## 2. 过程：顺着这条线索往上查

一条命令文本出现在配置里，要回答三个问题：

1. 谁写它、谁读它？——`update_vas_conf.lua`维护`vas`，前端读`status`、执行`on`/`off`。
2. 它能不能变？——`vas`本身由云端配置驱动更新；`matool setKV`、MQTT下发、插件、任何能写UCI的路径，都能改它。
3. 界面会不会告诉你它变了？——不会。界面上永远只是"开启/关闭"。

**一个旁证很能说明问题**：`invalid_page.on`里挂的是`/etc/init.d/http_status_stat`——这个脚本在固件里**根本不存在**，`status`去读的`http_status_stat.settings.enabled`也读不到。也就是说，**这段命令文本曾经（或本该）是另一种样子，或者写它的人从没验证过它能不能跑。**不管哪种，它都证明这个字段是"可被替换的数据"，不是硬编码逻辑。

---

## 3. 结果：改界面的三层，加上更深的两个方向

### 3.1 L1 · 入口显不显示，由返回的`modules`决定

后台首页的`init_info`接口返回里有一个`modules`字段，前端按它决定渲染哪些功能入口。Lua解密常量里能对上这三个名字：`init_info`、`modules`、`moduleOn`。

**含义**：服务端只要改这个字段，某个功能入口就能在界面上出现或消失。用户手里没有"上一版长什么样"的基线，**几乎不可能察觉**。

### 3.2 L2 · 开关的动作被换掉（最阴的一层）

L1是"多一个/少一个入口"；L2是"**入口还在、名字没变、动作变了**"。

`vas.*.on/off`是命令文本 → 可被云端KV或任何写UCI的通道替换 → 用户点下去执行的是别人写的命令，界面上仍然显示"已开启"。

### 3.3 L3 · 新增入口：插件位置已经留好

设备上实测存在：

```
/userdisk/appdata/2882303761517170443/      一个已存在的插件目录
/userdisk/appdata/chroot_file/{bin,lib,usr} 插件以root运行的chroot环境
/userdisk/appdata/app_infos/                已安装插件清单（当前为空）
```

配合`plugincenter`从云端拉`.mpk`包的路径，**新增一个功能页在技术上完全可行**，而且它跑在root chroot里。

### 3.4 一个真实案例：安全中心三个开关的"云端报喜"

来看看这套机制配上"没写完"会怎样。`etc/config/security`里有三个键——`malicious_url_firewall`、`virus_file_firewall`、`privacy_protection`。

- R4A的Web界面上**没有这三个开关**（安全中心页实测只有"无线访问控制/修改管理密码/管理后台访问控制"三块）。
- 但它们不是没人读：`XQSecurity.lua`会`uci set`它们，然后调用
  `forkExec("touch /etc/config/securitypage/enable.tag;/etc/init.d/securitypage restart")`
  最后`set_vas("security_page")`。
- 而`etc/config/securitypage`、`etc/init.d/securitypage`、`usr/sbin/securitypage`**全部不存在**；全固件搜`securitypage`，只有XQSecurity.lua里那两行。

**于是链路是：改一个值 → touch一个目录不存在的路径 → 重启一个不存在的服务 → 向云端报一句"我开了"。** 真正的拦截来自内核模块`http_match.ko`加上`tquery`从云端拉的规则，跟这三个开关无关。

### 3.5 实测：两行命令换掉一页，HTTP层零感知

前面讲的是改"配置/数据"；有人会问——直接换页面文件不行吗？固件根分区是squashfs只读的（实测`/usr`、`/www`都是RO）。

但"只读"只挡写文件，不挡在它上面盖一层。我们的实测步骤只有两步：

```sh
# 把替换内容放到可写分区（具体内容略）
# 再用 bind mount 盖住只读的模板文件（目标路径略）
mount --bind <可写文件> <只读模板>
```

结果：

| 项目 | 替换前 | 替换后 |
|---|---|---|
| `/web/setting/safe` 响应长度 | 26KB | **237字节** |
| URL / 端口 / 状态码 | — | **完全不变（200）** |
| 界面上能否看出被改过 | — | **不能，刷新即生效** |
| 还原 | — | `umount`，1秒 |

全程没动固件、没动OTA、没装插件、没改nginx配置。**结论：只读分区不是安全边界，拿到root的人本就能改任何页面；真正要防的是"不用root也能改"的那几层——L1和L2。**

### 3.6 再往上：L4和L5

- **L4 · 改你正在访问的网页**：`himan`常驻，启动参数把`sn`、`deviceId`、`hardware`、`rom`、`channel`拼在通知/拉规则的URL里；配套21个自研内核模块（`http_content_type_mark`、`http_apk_plus`、`nf_tcp_proxy`等）做内核态HTTP识别与响应体改写。**这一层改的不是路由器后台，是你手机/电脑访问的网页。**
- **L5 · 换整份固件**：`otapredownload`每天03/04/05点各试一次，有新版下13.4MB整包；是否自动刷写看`otapred.settings.auto`——而`vas.auto_upgrade`正好能改它。

**三层小结**：

| 层 | 改什么 | 怎么改 | 用户感知 |
|---|---|---|---|
| L1 | 入口显隐 | 改`modules`布尔 | 无 |
| L2 | 开关动作 | 改`vas.*.on/off`命令串 | 无（界面照旧） |
| L3 | 新增入口 | 装插件 | 可能看到"插件"字样 |
| L4 | 访问的网页 | 内核改写 | 一般不可见 |
| L5 | 整个固件 | OTA | 要你点/或按开关自动 |

---

## 4. 怎么自己检查

```sh
# 1. 开关的动作有没有被换过：on/off 里出现陌生命令串 = 被改
cat /etc/config/vas
grep -rn 'option on\|option off' /etc/config/vas

# 2. 有没有多出来的功能入口/模块（看返回的 modules 与界面是否对得上）
cat /etc/config/module 2>/dev/null

# 3. 有没有装过插件
ls -l /userdisk/appdata/app_infos/ ; ls /userdisk/appdata/

# 4. 配置有没有被"远处改过"：看可疑的mtime
ls -lt /etc/config/ | head

# 5. 网页有没有被中间改：同一URL直连 vs 经路由器访问，比响应长度/哈希
```

**判断标准**：`vas`的`on/off`里只要出现不是`uci set / uci commit / matool / /etc/init.d/<已知>`形状的片段，就值得逐字看。看到`securitypage`、`http_status_stat`这类不存在的路径，说明你正在看一段已经坏掉或早已被换过的文本——参考价值大于实用价值。

---

## 5. 建议

1. **别把"界面上的开关"当安全边界。** 它可能只是数据，数据会被替换；真正生效的是代码路径（本仓库01篇给了逐项核对的方法）。
2. **权限来源决定风险**：能改UI的三条路里，"云端下发/已登录凭据"才是外部风险；"拿到root后bind mount"本质是设备已经失守，两回事，不要混为一谈。
3. **要彻底断掉这套机制，换固件**：`vas`命令串、`modules`、插件chroot、内核HTTP改写模块，全是那54个自研包里的东西（见05篇）；刷OpenWrt后整层消失。
4. **保留证据**：如果是为了审计/取证，动设备前先把`/etc/config/vas`、`/etc/config/module`、`/etc/config/security`这类配置原样读出来留档（只读，不写设备），再拿来比对。

---

## 6. 边界

- 本文只讲机制和取证方法，**不提供任何替换文本、不提供可用的`vas`载荷、不给出bind mount的目标路径和替换页内容**。
- 文中提到的命令注入，公开编号为CVE-2023-26319（2023-08公开，之后修复）。这是一条**已有公开修复**的历史漏洞，本文只是复现与机制分析的背景，不主张新发现，也不对官方受影响机型清单下结论。
- L1的`modules`机制依据：`init_info`的实测返回字段 + Lua解密常量里的字段名；未抓取"云端改字段后界面即时变化"的完整过程。
- L3依据：设备上目录实测存在 + `plugincenter`的下载路径字符串；未真的安装一个插件。
- bind mount实测只在本机做了一次、测完已`umount`。

---

## 7. FAQ

**Q：安全中心里的"恶意网址防火墙/病毒文件防火墙/隐私保护"开了有用吗？**
A：在R4A 2.28.38上，界面上根本没有这三个入口；写了它们也只是改一个值 + 去启动一个不存在的服务 + 向云端报一句"已开"。实际拦截来自内核模块和云端规则，与这三个开关无关。

**Q：为什么要把开关做成命令，不怕出事吗？**
A：设计动机不难理解——一套固件要配不同地区/不同付费服务，把"动作"做成配置文本就能远程开关功能，不用发固件。代价是**开关的语义从代码变成了数据**：数据的可信度取决于谁能写它，而不是取决于代码审核。

**Q：我的开关会不会已经被换了？**
A：查`/etc/config/vas`（第4节）。如果`on/off`里是标准形状（`uci set ...`、`matool ...`、`/etc/init.d/...`），没被改；出现乱七八糟的命令串就要追问来源。注意：`cron_fixup`那类开机重写也会改配置，但只碰crontab。

**Q：页面被换成另一个样子，怎么看？**
A：页面替换发生在服务端渲染前（`mount --bind`盖住模板），HTTP层没有任何异常，端口/状态码/URL都不变。只能在设备上用`mount | grep bind`或对比模板文件校验和发现——**这也说明"远程改UI"的检测必须看设备，不能只看网络层。**

**Q：那到底怎么防？**
A：两句话：不信任"开关的显示"，只信任"代码里谁在执行"；最彻底的是换固件，其次是别把已登录凭据/云端账号交到不可信的人手里。

---

## 8. 数据来源

| 证据 | 位置 |
|---|---|
| `vas` 的on/off命令串原文 | 固件`etc/config/vas`；取证快照`08_数据与行为证据/config_vas` |
| `modules`字段与`init_info` | `init_info`接口返回；Fate/Z解密Lua常量（`init_info`、`modules`、`moduleOn`） |
| 插件目录与chroot环境 | `/userdisk/appdata/{2882303761517170443,chroot_file,app_infos}` 目测 |
| 安全中心链路 | `XQSecurity.lua`解密常量；前端实测截图`05_safe`；固件全量搜索`securitypage`仅命中Lua字符串 |
| bind mount 替换实测 | 本机实测：26KB→237字节、HTTP 200、umount还原 |
| `himan` 启动参数 | `etc/init.d/himan.sh`原文 |
| 21个内核HTTP/NAT模块 | `lib/modules/3.10.14/`文件清单 |
| CVE-2023-26319 | 公开公告与第三方分析（2023-08） |
