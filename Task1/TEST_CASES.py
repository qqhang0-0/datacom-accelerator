#!/usr/bin/env python3
"""
Datacom 自动化测试套件 - TEST_CASES.py
用于在本地安全、稳定地复现生产环境中的数据污染漏洞。
"""

import os
import unittest
from process_data import DataProcessor


class TestDataProcessorBug(unittest.TestCase):
    """测试 DataProcessor 类在极端/脏数据输入下的鲁棒性。"""

    def setUp(self):
        """测试前置准备：初始化处理器对象。"""
        # 传入一个虚拟的文件名，我们不实际读取它，而是直接通过内存注入数据
        self.processor = DataProcessor("dummy_customers.csv")

    def test_export_data_type_pollution_failure(self):
        """精准复现错误日志中的：'dict' object has no attribute 'keys'"""
        print("\n[TEST] 正在启动 Python 漏洞复现测试...")

        # 🎯 正常情况下，self.customers 内部的每个值都应该是一个字典（dict）
        normal_customer = {
            "name": "Jasper Chen",
            "email": "jasper@datacom.com",
            "join_date": "2026-05-27",
            "total_spent": 100.0,
            "transaction_count": 2,
        }

        # 🎯 制造“犯罪现场”：注入导致崩溃的脏数据
        # 模拟上游函数因为遇到某些缺失或异常的交易记录，不小心把 CUST002 的数据结构污染成了一串“字符串”
        # 字符串（str）对象在 Python 中绝对没有 .keys() 方法，这将完美触发类型突变异常
        self.processor.customers = {
            "CUST001": normal_customer,
            "CUST002": "This is dirty data, a plain string with NO .keys() method!",
        }

        print("[TEST] 正在向带有严重缺陷的 export_customer_data 函数投喂污染数据...")

        # 调用有问题的函数，尝试导出 CSV 报表
        # 当代码走到 next(iter(self.customers.values())).keys() 时，如果正好撞上这个字符串，就会直接爆出异常
        result = self.processor.export_customer_data(
            "test_output_reproduction.csv", "csv"
        )

        # 💡 大厂断言规范（Assertion）：
        # 原代码遇到崩溃会返回 False。我们的测试期望它【防御失败并返回 False】，从而验证漏洞存在
        self.assertFalse(
            result, "【测试失败】：函数在遭遇未知脏数据时居然没有捕获或错误返回！"
        )
        print(
            "[TEST] 测试通过：成功捕捉到由于数据类型污染导致的函数防御失败现象！"
        )

    def tearDown(self):
        """测试后置清理：移除测试过程中产生的临时文件。"""
        if os.path.exists("test_output_reproduction.csv"):
            os.remove("test_output_reproduction.csv")


if __name__ == "__main__":
    # 执行单元测试
    unittest.main()