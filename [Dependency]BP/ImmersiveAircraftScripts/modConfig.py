# -*- coding: utf-8 -*-

#  [建议模组名称 (命名空间) 在一开始就可以确定, 以免中途更改导致测试时出现世界数据缺失]
ModName = __file__.rsplit('/' if '/' in __file__ else '.', 2)[-2]
