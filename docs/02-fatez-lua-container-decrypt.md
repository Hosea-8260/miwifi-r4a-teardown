# 小米路由器R4A固件里的Lua不是明文：Fate/Z容器与定长XOR解密

> **English**: Xiaomi MiWiFi R4A (ROM 2.28.38) ships 167 `.lua` files in a custom "Fate/Z" container. Every string constant is encrypted with a length-dependent single-byte XOR: `plain[i] = cipher[i] ^ ((0x44 + 13*(L-1)) & 0xFF)`, where `L` is the field length including its trailing NUL. A 40-line scanner recovers 33,693 valid strings / 8,212 distinct plaintexts, including API paths, command templates and regexes.

**一句话**：固件把Lua的字符串常量做成了"按字段长度决定密钥的定长XOR"——没有换算法，也没有藏密钥；拿到字段长度就能解。用"常量类型`0x07` + 长度 + 结尾`0x00`"三个条件，就能从字节流里把加密串筛出来。

| 项 | 实测值 |
|---|---|
| 样本 | 小米路由器R4A，ROM 2.28.38（构建2019-02-22）的`/usr/lib/lua` |
| `.lua`文件总数 | 175 |
| 带Fate/Z文件头的`.lua` | **167** |
| 至少解出1条字符串的文件 | 166 |
| 解出字符串（含重复） | **33,693条** |
| 去重后的可读明文 | **8,212条** |
| 典型内容 | API路径、`system()`命令模板、过滤正则、配置键名 |
| 完整结构解析可用性 | 按proto布局只跑通**14/167**个文件（见§5） |

## 1. 文件头

前16个字节在所有167个文件里完全一致：

```
1b 46 61 74 65 2f 5a 1b    "Fate/Z"（带0x1b边框，8字节）
51 00 01 04 04 04 08 04    8字节头（167个文件中相同）
offset 16 起                 proto/常量区
```

"Fate/Z"是文件头自报的标识，不是官方命名，本文沿用它指代这套容器格式。文件后缀仍是`.lua`，但内容不是标准Lua字节码，也不是明文源码。

## 2. 字符串常量长什么样

在常量区里，一个字符串常量是：

```
0x07            // 常量类型：7 = string
<L: uint32 LE>  // 字段长度L（含结尾的0x00）
<cipher: L字节> // 密文
```

解密公式：

```
key       = (0x44 + 13 * (L - 1)) & 0xFF
plain[i]  = cipher[i] ^ key
```

注意密钥**只由长度L决定**：同长度的字段共用同一个单字节key，字段内每个字节都异或同一个值。所谓"加密"实质是定长XOR混淆。

## 3. 为什么能直接扫出来

扫描器不做完整反编译，只按三个条件过滤候选位置：

1. 当前字节是`0x07`；
2. 后接`uint32 LE`长度`L`，满足`1 ≤ L ≤ 4096`，且`L`不超过文件剩余长度；
3. 用上面公式解出的`L`字节里，**末尾是`0x00`**，其余字节**全部可打印**（0x20–0x7E及`\t\n\r`）。

三个条件同时满足时，误命中率极低；同一文件里重复扫到也按出现次数计入（所以有"含重复"和"去重"两个数）。

核心逻辑（完整脚本见[`tools/fatez_decrypt.py`](../tools/fatez_decrypt.py)）：

```python
def scan_file(data: bytes):
    out = []
    for off in range(16, len(data) - 6):
        if data[off] != 7:
            continue
        length = struct.unpack_from("<I", data, off + 1)[0]
        if not (1 <= length <= 4096) or off + 5 + length > len(data):
            continue
        cipher = data[off + 5:off + 5 + length]
        if 0 in cipher:
            continue
        k = (0x44 + 13 * (length - 1)) & 0xFF
        plain = bytes(b ^ k for b in cipher)
        if plain[-1] != 0:
            continue
        body = plain[:-1]
        if all(b in PRINTABLE for b in body):
            out.append(body.decode("utf-8", "replace"))
    return out
```

## 4. 解出来的东西是什么

解出的字符串是固件自己的常量，不是运行时数据。例如（均来自这台R4A的`/usr/lib/lua`）：

```
/api/misystem/extendwifi_config_pull
/cgi-bin/luci/api/xqsystem/login
(sleep 2; /usr/sbin/sysapi webinitrdr set off; reboot;)
```

拿到这8,212条明文的意义：

- **从黑盒变清单**：哪个API入口存在、哪个脚本调用了`sysapi`、参数被拼进哪条命令模板、过滤正则拦截哪些字符——都能直接检索；
- **是后续分析的"地图"**：做接口对照、配置键引用统计、找命令拼接点时，先有这份常量表，比逐个盲测快得多；
- **不替代反编译**：这里只有字符串常量，没有函数边界、控制流和指令语义。能回答"有哪些字符串"，不能直接回答"哪段代码在什么条件下执行"。

## 5. 一个需要说清的限制：完整结构解析只对14/167成立

按"source串 + 12字节未知块 + codecount/指令 + constcount/常量 + 嵌套proto"的推测布局，对167个文件逐个做结构化解析：

| 结果 | 数量 |
|---|---|
| 完整解析且恰好走到文件末尾 | **14** |
| 中途失败（`bad const`或长度越界） | **153** |

失败原因不在密钥，而在布局假设：这167个文件不全套用同一种结构（常量类型/嵌套格式存在差异）。因此**本文的解密器不依赖完整布局**，走的是常量区启发式扫描；这就是它能覆盖167个文件、而硬解析只能覆盖14个的原因。

## 6. 复现

```bash
python tools/fatez_decrypt.py <rootfs>/usr/lib/lua -o out/
```

实测输出（在R4A 2.28.38的`/usr/lib/lua`上）：

```
lua_files=175 fatez_header=167 files_with_strings=166
string_occurrences=33693 unique_strings=8212
output=.../out
```

产物：

| 文件 | 内容 |
|---|---|
| `out/strings.txt` | 去重明文，按字典序排列 |
| `out/strings_by_file.txt` | 按文件分组，保留出现顺序与重复 |

脚本只依赖Python 3标准库，不改设备、不需要设备在线。

## 7. 边界与说明

- **只在R4A（ROM 2.28.38）上实测**；其他型号、其他ROM的容器布局与密钥规则未验证，不要直接外推。
- 解密的是字符串常量，不是完整Lua源码；需要控制流请走反编译/动态分析。
- 仅用于本人合法持有固件的分析。

## 8. FAQ

**Q：小米路由器固件里的Lua为什么打不开、全是乱码？**
A：R4A 2.28.38的167个`.lua`不是明文也不是标准字节码，而是以`1B 46 61 74 65 2F 5A 1B`（"Fate/Z"）开头的自定义容器，字符串常量用定长XOR混淆。

**Q：Fate/Z容器的解密公式是什么？**
A：字符串常量格式为`0x07 + uint32LE长度L + L字节密文`（L含结尾0x00），密钥`(0x44 + 13*(L-1)) & 0xFF`，逐字节异或；解出后末尾应为0x00且其余可打印。

**Q：为什么密钥能算出来？**
A：密钥只依赖公开字段长度L，且每个字段长度不同；不需要找key，也不存在密钥管理。它防的是直接`strings`，不是防逆向。

**Q：能解出多少内容？**
A：167个文件共解出33,693条有效字符串，去重后8,212条，覆盖API路径、命令模板、正则与配置键名。

**Q：能不能直接拿这套方法解其他小米固件？**
A：未验证。本文只对R4A 2.28.38实测；其他固件先检查文件头是否仍为`\x1bFate/Z\x1b`以及字符串常量是否仍用`0x07`前缀。

## 9. 数据来源

- 样本：R4A ROM 2.28.38根文件系统`/usr/lib/lua`（共175个`.lua`）。
- 工具：仓库内[`tools/fatez_decrypt.py`](../tools/fatez_decrypt.py)（Python 3标准库，无第三方依赖）。
- 统计口径：字符串"含重复"指按文件、按扫描位置计数的全部命中；"去重"指对全部命中取集合后的数量。
