# 小米路由器R4A的配置备份：加密密钥印在登录页源码里

> **English**: On Xiaomi MiWiFi R4A (ROM 2.28.38) the AES key in `/etc/config/cfgbackup` is byte-for-byte the same constant shipped in the public login page (`g.js.htm:155`), and the same key is used to sign the login handshake. The "encrypted" config backup (Wi-Fi password, PPPoE account, SN, MAC) is therefore obfuscation, not encryption. Same firmware also: "upload logs" uploads to the cloud, and factory-reset reporting goes over plain HTTP with an MD5 signature.

**一句话**：配置备份包确实是AES加密的——但解密密钥就写在每个访客都能打开的登录页里，和登录签名用的是同一把。

- 测试对象：小米路由器R4A千兆版，ROM 2.28.38
- 采集方式：读`/etc/config/cfgbackup`、`/etc/init.d`与Lua脚本原文、拆包对比前端文件、抓取实际请求
- 前提：这一段讲的是**登录之后**（或已经能打开管理页）会遇到的事

---

## 1. 起因：导出的备份包到底加没加密

系统状态页里有"备份与恢复"。点导出，得到一个备份包，里面按设计会含：WiFi名称与密码、PPPoE账号、SN、MAC、网络配置。

审计时自然要问一句：**这个包是明文还是加密的？** 如果是加密的，密钥从哪来、谁能拿到？

---

## 2. 过程：一把密钥，三处出现

### 2.1 配置文件说：AES，密钥在此

`/etc/config/cfgbackup`原文：

```
config settings 'encryption'
    option method 'aes'
    option key 'a2ffa5c9be07488bbb04a3a47d3c5f6a'
```

看起来是正常的：算法AES、密钥一串32位十六进制。

### 2.2 顺着这串密钥搜，搜到了登录页

在`02_rootfs/usr/lib/lua/luci/view/web/inc/g.js.htm`第155行，同一串字符出现：

```
a2ffa5c9be07488bbb04a3a47d3c5f6a
```

这是**未登录状态下就能打开的登录页**里带的JS常量。

### 2.3 再搜，登录握手也用它

登录接口的签名材料是：

```
key   = a2ffa5c9be07488bbb04a3a47d3c5f6a
nonce = "0_<mac>_<ts>_<rand>"
sig   = SHA1(nonce + SHA1(pwd + key))
```

三处对上了：**配置备份的AES密钥 = 登录页JS里的常量 = 登录握手签名用的key。**

结论不是"密码被破了"，而是：**这个"加密备份"的保密性等于0**。任何拿到备份文件的人，只要打开过这台路由器的登录页（缓存里、页面源码里、或者直接拆一份同版本固件），就有解密密钥。

---

## 3. 结果：这个坑有多深

| 项 | 状态 |
|---|---|
| 备份包有没有加密 | 有，AES |
| 密钥是否每台设备不同 | **不是**，固件内静态常量，同一版本所有设备相同 |
| 密钥能否从公开页面取到 | **能**，`g.js.htm:155` |
| 备份包含什么 | WiFi密码、PPPoE账号、SN、MAC、网络/局域网配置 |
| 谁受影响 | 2.28.38固件的R4A；以及导出过备份包并流出过该文件的用户 |

顺带一句：**这说明"加密"两个字本身没有意义，要问密钥从哪来。** 静态密钥、还放在公开页面里的加密，和把密码写在便签上贴在机身上，安全强度是一样的。

---

## 4. 同一批"登录后才成立"的另外三件事

既然登录态已经不是安全边界，顺手把同一层的其他发现列在一起。

### 4.1 "上传日志"不是导出，是往云端发

系统状态页上的"上传日志"按钮，背后的脚本是`logupload.lua`。解密它的字符串后能看到完整链路：

```
/tmp/log_upload_pid
/tmp/log.zip
/data/usr/log/log.zip
uploadLogFile
/usr/sbin/log_collection.sh
killall -s 10 noflushd 2>/dev/null
/sbin/flash_led 3
```

其中`require xiaoqiang.util.XQNetUtil` + `uploadLogFile`说明它是**网络上传**，不是"下载到本地"。

而且它不是只有你点按钮才跑：`usr/sbin/boot_check`里有两段——

```sh
if [ -f "/data/usr/log/log.zip" ]; then
    /usr/sbin/logupload.lua 0 3 0 &
fi
if [ -f "/data/usr/log/sysmonitor.log.gz" ]; then
    /usr/sbin/logupload.lua 0 3 0 "/data/usr/log/sysmonitor.log.gz" &
fi
```

**开机时若发现上次留下的日志包，就自动上传。** 用户视角的"导出诊断"，实际动作是"把日志送到厂商服务器"。

### 4.2 恢复上报：明文HTTP + 可预测的MD5签名

`usr/sbin/recovery_info_sync.sh`原文（节选）：

```sh
REQUEST_URL="http://api.miwifi.com/report_recovery?"
local device_id=`nvram get nv_device_id`
local secret=`nvram get nv_channel_secret`
local nonce=`date | md5sum | cut -d' ' -f1`
local signature=`echo -n ${secret}${nonce} | md5sum | cut -d' ' -f1`
wget ${REQUEST_URL}"device_id="${device_id}"&nonce="${nonce}"&signature="${signature}
```

三处问题：

1. `http://`——整条请求明文过网；
2. `nonce`取的是`date`输出的MD5，**秒级可预测**——重放窗口极小但存在；
3. `device_id`直接出现在URL查询串里，和签名一起暴露。

### 4.3 `stok`在URL里，页面还引用外部域

登录后的所有请求长这样：

```
http://192.168.31.1/cgi-bin/luci/;stok=<会话令牌>/web/home
```

`stok`直接跟在路径里（不是Cookie、不是Header）。而登录后的页面源码里引用了`s.miwifi.com`的JS/CSS资源——浏览器在请求这些外部资源时，按规范会在`Referer`里带上当前页面地址，**也就带上了带`stok`的完整URL**。再加上整站是HTTP明文，同网段抓包也能看到。

---

## 5. 建议

1. **别把导出的备份包当加密文件传。** 它和明文等价；要传就用别人传不了的方式。
2. **"上传日志"这个按钮，知道它会发到云端再决定点不点。** 真要本地留证据，用设备命令行自己打包、走自己的通道。
3. **管理口令再怎么改，也挡不住备份包泄露。** 因为密钥在固件里，不在你的口令里。
4. **换固件是最彻底的解法。** 这四件事全部长在那54个自研包里（见05篇），刷OpenWrt后整套机制不存在。
5. **保留证据**：导出备份包前，先把`cfgbackup`原文和`g.js.htm`相关行一起存下来，两者对照才能说明"密钥公开"这回事。

---

## 6. 边界与免责

- 配置备份的密钥来自**固件静态内容**，不是从任何一台具体设备上提取的；本文不针对任何个人设备。
- `logupload`的"上传到云端"结论来自其脚本字符串与调用位置（`XQNetUtil`、`uploadLogFile`、`boot_check`）；**没有独立抓包确认目标域名**，这一条标注为"推断自脚本常量"。
- 恢复上报脚本的原文可复验；其实际被触发的频率取决于恢复流程，本文不声称它是定期任务。
- `stok`经`Referer`外带是一条"规范上会发生"的路径：**未抓包实证**，只陈述机制与页面引用外部资源这一事实。

---

## 7. FAQ

**Q：密钥都公开了，别人能直接登我的路由器吗？**
A：不能仅凭密钥登录——登录还要你的管理密码。这个密钥影响的是**备份包保密性**与**登录签名可伪造性**（配合弱口令/重放场景），不是"免密登录"。

**Q：我改了管理密码，备份包就安全了吗？**
A：不。备份加密用的是固件里的静态key，和你改不改密码无关。

**Q：上传日志到底传了什么？**
A：脚本打包的是`/tmp/log.zip`与`/data/usr/log/sysmonitor.log.gz`（系统日志/监控日志）。具体打包内容未逐项核验，只确认了"打包后经网络上传"这个动作。

**Q：那到底怎么才能安全地用这台路由器？**
A：三步：管理面不要暴露WAN→管理密码用你没在别处用过的强口令→能刷就刷掉。不刷的话，至少知道它把什么发到哪去了（04篇有清单）。

---

## 8. 数据来源

| 证据 | 位置 |
|---|---|
| `cfgbackup`的AES密钥原文 | `02_rootfs/etc/config/cfgbackup` |
| 登录页同值常量 | `02_rootfs/usr/lib/lua/luci/view/web/inc/g.js.htm`第155行 |
| 登录签名公式 | 登录相关Lua/JS；`06_审计报告.md`§3.2 |
| `logupload.lua`字符串与`boot_check`调用 | 解密后的Lua常量；`02_rootfs/usr/sbin/boot_check` |
| `recovery_info_sync.sh`原文 | `02_rootfs/usr/sbin/recovery_info_sync.sh` |
| `stok`在URL、页面引用`s.miwifi.com` | 登录后实际请求URL与页面源码 |
