# -*- coding: utf-8 -*-
"""翻译文本格式化 (双端共用, 不依赖引擎)."""
import re

# 原版 TranslatableContents.FORMAT_PATTERN
_FORMAT = re.compile(r"%(?:(\d+)\$)?([A-Za-z%]|$)")
# 原版 Language.UNSUPPORTED_FORMAT_PATTERN: 载入语言文件时把 %d, %.2f, %1$d 等换成 %s / %1$s
_UNSUPPORTED_FORMAT = re.compile(r"%(\d+\$)?[\d.]*[df]")


def ToUtf8(value):
    """转成 utf-8 str (引擎接口收发 str; GetChinese 返回 unicode); 非字符串先 str()."""
    if isinstance(value, unicode):
        return value.encode("utf-8")
    return value if isinstance(value, str) else str(value)


def FormatTranslation(template, args):
    """按原版规则把参数填进翻译文本: 先同原版载入语言文件时把 %d / %f 类格式符换成 %s (Language.loadFromJson),
    再按 TranslatableContents 填参数.

    只认 %s, %n$s 与 %%; 遇到其他格式符, 格式符之外的孤立 %, 或参数不够时, 与原版一样整段原样显示.

    :param template: 翻译后的文本 (str 或 unicode)
    :param args: 参数序列, 按 %s 出现顺序或 %n$s 的 n 取用
    :return: utf-8 str
    """
    template = _UNSUPPORTED_FORMAT.sub(lambda match: "%" + (match.group(1) or "") + "s", ToUtf8(template))
    parts = []
    nextIndex = 0
    end = 0
    for match in _FORMAT.finditer(template):
        literal = template[end:match.start()]
        if "%" in literal:
            return template
        parts.append(literal)
        end = match.end()
        kind = match.group(2)
        if kind == "%" and match.group(0) == "%%":
            parts.append("%")
            continue
        if kind != "s":
            return template
        if match.group(1):
            index = int(match.group(1)) - 1
        else:
            index = nextIndex
            nextIndex += 1
        if not 0 <= index < len(args):
            return template
        parts.append(ToUtf8(args[index]))
    tail = template[end:]
    if "%" in tail:
        return template
    parts.append(tail)
    return "".join(parts)
