# miwifi-r4a-teardown

小米路由器R4A（ROM 2.28.38）固件与设置实测研究。所有结论来自本人自持设备上的只读采集：整片16MB flash镜像、根文件系统、运行时取证与真机界面实测。

*Field notes on Xiaomi MiWiFi R4A (firmware 2.28.38): what the router's settings actually do, measured on real hardware.*

## 文章

| # | 文章 | 主题 |
|---|---|---|
| 01 | [设置实测：哪些开关真的有用](docs/01-settings-placebo-audit.md) | 信号强度3dB、双频合一、弱信号剔除、安全中心三项、自动测速、定时重启 |
| 02 | [Fate/Z容器与定长XOR解密](docs/02-fatez-lua-container-decrypt.md) | 167个加密Lua、33,693条字符串/8,212条明文、解出公式与工具 |
| 03 | [不拆机导出整片16MB Flash](docs/03-full-flash-dump-without-soldering.md) | 命令通道45字符上限、10段分区偏移、dd/HTTP取回、MD5校验 |

## 工具

| 工具 | 用途 |
|---|---|
| [`tools/fatez_decrypt.py`](tools/fatez_decrypt.py) | 批量解出Fate/Z容器Lua字符串常量（Python 3标准库） |
| [`tools/carve_mtd.py`](tools/carve_mtd.py) | 按偏移把16MB整片镜像切成10个分区并校验魔数 |

后续文章陆续补充。

## 测试环境

| 项 | 值 |
|---|---|
| 型号 | 小米路由器R4A（MT7621） |
| ROM | 2.28.38（构建2019-02-22） |
| 内核 | Linux 3.10.14 |
| 测试时间 | 2026-12 |

## 方法与口径

- 每个结论都给出设备上的可复现读数（驱动值/进程/配置），不依赖接口自报值；
- 结论限定在该型号该版本，不外推到其他固件；
- SN、MAC、SSID等设备标识不公开，文中命令使用占位符。

## 范围与合法边界

- 仅限本人合法持有的设备与固件研究；
- 不提供针对未修复漏洞的可利用细节或完整利用工具；
- 未经授权，请勿将任何方法用于他人设备或网络。

## License

代码与命令示例：MIT（见`LICENSE`）。文档内容：CC BY 4.0。
