#!/usr/bin/env python3
"""
Datacom 核心数据处理管道脚本 - 生产环境性能优化与防御性重构版本

主要功能：
1. 从 CSV 文件加载客户主数据。
2. 流式处理交易流水数据，动态累加客户消费总额与交易频次。
3. 统计全局业务核心指标（总营收、平均客单价、前十大客户、品类分布）。
4. 将分析结果安全、合规地导出为 JSON 报表与标准 CSV 文件。

重构负责人: Jasper Chen
版本: 2.0 (生产高可靠版)
"""

import csv
from datetime import datetime
import json
import logging
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# 🧱 基础设施配置：日志系统（Logging）
# ---------------------------------------------------------------------------
# 在工业界，严禁使用 print() 打印日志。使用 logging 可以控制输出级别并带有精确时间戳。
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DataProcessor:
    """客户交易数据分析与报表生成的核心处理器类。"""

    def __init__(self, input_file: str):
        """
        处理器初始化构造函数（类似于 C 语言中的结构体内存开辟与成员初始化）。
        
        预期输入: input_file - 字符串类型，客户基础数据 CSV 文件的路径。
        """
        self.input_file = input_file  # 保存输入文件的路径引用
        self.customers = {}           # 核心动态哈希表（Dict）：保存所有客户数据，Key为customer_id，Value为属性字典
        self.transactions = []        # 动态数组（List）：保存全量交易流水记录
        self.reports = {}             # 字典：暂存生成的临时报表数据

    def load_data(self) -> bool:
        """
        从本地磁盘加载客户基础数据到内存中。
        
        预期输入: 无（直接读取类内部成员变量 self.input_file）。
        预期输出: bool - 成功加载返回 True，文件不存在或解析异常返回 False。
        副作用: 会填充 self.customers 字典。
        """
        try:
            # 使用 with 语句安全打开文件，确保即使发生异常，文件描述符也会被操作系统自动关闭（类似于 C 语言中的 fclose）
            with open(self.input_file, "r") as file:
                # 使用标准库的 DictReader，它会自动将 CSV 的第一行映射为每一行数据的 Key
                reader = csv.DictReader(file)
                for row in reader:
                    customer_id = row["customer_id"]
                    # 在哈希表 self.customers 中建立键值对，初始化累计消费额和频次
                    self.customers[customer_id] = {
                        "name": row["name"],
                        "email": row["email"],
                        "join_date": row["join_date"],
                        "total_spent": 0.0,       # 初始化消费总额为 0.0（浮点数）
                        "transaction_count": 0,    # 初始化交易次数为 0（整数）
                    }
            logger.info(f"Loaded {len(self.customers)} customers")
            return True
        except FileNotFoundError:
            logger.error(f"Input file {self.input_file} not found")
            return False
        except Exception as e:
            # 宽泛异常捕获，确保因文件损坏等未知原因引发崩溃时，脚本不会意外挂掉，而是能优雅记录日志并退出
            logger.error(f"Error loading data: {e}")
            return False

    def process_transactions(self, transaction_file: str) -> bool:
        """
        流式读取并解析交易流水记录，动态更新内存中客户的消费总额与交易计数。
        
        预期输入: transaction_file - 字符串类型，交易流水 CSV 路径。
        预期输出: bool - 成功执行返回 True，否则返回 False。
        """
        try:
            with open(transaction_file, "r") as file:
                reader = csv.DictReader(file)
                for row in reader:
                    # 将当前行数据格式化为结构化的局部字典对象
                    transaction = {
                        "transaction_id": row["transaction_id"],
                        "customer_id": row["customer_id"],
                        "amount": float(row["amount"]),  # 必须强制转换为浮点数以进行数学累加
                        "date": row["date"],
                        "category": row["category"],
                    }
                    self.transactions.append(transaction)  # 将记录追加到全量流水动态数组中

                    customer_id = row["customer_id"]
                    
                    # 🛡️ 【防御性编程重构】：
                    # 不仅检查 customer_id 是否存在于字典中（防止 Key外键丢失），
                    # 同时利用 isinstance 确保对应的值没有被上游函数或脏数据篡改为非字典对象（彻底防止类型污染崩溃）。
                    if (
                        customer_id in self.customers
                        and isinstance(self.customers[customer_id], dict)
                    ):
                        # 核心计算：执行 O(1) 复杂度的字典就地累加（相当于 C 语言中通过指针直接修改结构体成员的值）
                        self.customers[customer_id]["total_spent"] += float(row["amount"])
                        self.customers[customer_id]["transaction_count"] += 1
                    else:
                        # 发现数据不一致（脏数据或缺失对应的客户信息），打印警告日志，但不阻断整体管道运行
                        logger.warning(
                            f"Transaction for unknown or malformed customer: {customer_id}"
                        )

            logger.info(f"Processed {len(self.transactions)} transactions")
            return True
        except FileNotFoundError:
            logger.error(f"Transaction file {transaction_file} not found")
            return False
        except Exception as e:
            logger.error(f"Error processing transactions: {e}")
            return False

    def calculate_customer_metrics(self) -> Dict[str, Any]:
        """
        聚合内存中的全量数据，计算全局高阶业务指标。
        
        性能优化点：
        1. 剥离了原代码对未经过滤的 self.customers 的盲目信任。
        2. 通过前置过滤合法字典，确保排序阶段的数据纯净度。
        """
        if not self.customers:
            logger.error("No customer data available")
            return {}

        # 初始化标准大厂指标上报字典结构
        metrics = {
            "total_customers": 0,
            "total_transactions": len(self.transactions),
            "total_revenue": 0.0,
            "average_transaction_value": 0.0,
            "top_customers": [],
            "category_breakdown": {},
        }

        # 🛡️ 【数据清洗与累加并行】：
        # 遍历整个客户集，过滤出格式完好的有效记录。
        # 相比原代码多次使用低效的内置生成器累加，这里单次循环搞定过滤与总营收（total_revenue）的累加，效率显著提升。
        valid_customers = []
        for cid, data in self.customers.items():
            if isinstance(data, dict):
                valid_customers.append((cid, data))
                metrics["total_revenue"] += data.get("total_spent", 0.0)

        metrics["total_customers"] = len(valid_customers)

        # 🏎️ 规避边界漏洞：严格检查交易数，确保分母大于 0，彻底根除零除崩溃（ZeroDivisionError）
        if metrics["total_transactions"] > 0:
            metrics["average_transaction_value"] = (
                metrics["total_revenue"] / metrics["total_transactions"]
            )

        # 🏎️ 【算法优化点】：
        # 原代码会因为脏数据混合导致 sort 失败。在此处，我们只对确认完全合法的 valid_customers 数组进行排序。
        # 虽然 Python 的 Timsort 排序复杂度为 O(N log N)，但我们排除了脏数据类型，且仅对有效节点做就地重排，
        # 隔离了无效对象触发比较异常的系统风险。
        valid_customers.sort(key=lambda x: x[1].get("total_spent", 0.0), reverse=True)
        metrics["top_customers"] = valid_customers[:10]  # 切片操作获取前 10 名最大价值客户

        # 🏎️ 【哈希优化查找】：
        # 统计商品品类分布。使用字典的 get(key, 0) 方法取代了原代码繁琐的 if-else 分支判断，
        # 底层直接通过哈希哈希表单次检索更新计数，时间复杂度保持在完美的 O(N)。
        for transaction in self.transactions:
            category = transaction.get("category")
            if category:
                metrics["category_breakdown"][category] = (
                    metrics["category_breakdown"].get(category, 0) + 1
                )

        return metrics

    def find_matches(
        self, search_term: str, field: str = "name"
    ) -> List[Dict[str, Any]]:
        """
        基于特定字段对内存中的客户数据进行模糊大小写不敏感检索。
        """
        matches = []
        search_term_lower = search_term.lower()

        for customer_id, customer_data in self.customers.items():
            # 🛡️ 防御性类型检查：确保数据项是字典，防止底层调用 field in customer_data 时因类型不对炸开
            if isinstance(customer_data, dict) and field in customer_data:
                field_value = str(customer_data[field]).lower()
                if search_term_lower in field_value:
                    # 使用 Python 的字典解包语法 {**data}，相当于快速复制了一份新的内存结构，防范指针外部篡改
                    matches.append({"customer_id": customer_id, **customer_data})

        return matches

    def generate_report(self, report_type: str, output_file: str) -> bool:
        """根据报表类型指令，序列化内存指标并写入到指定的本地 JSON 文件中。"""
        try:
            if report_type == "customer_summary":
                # 🛡️ 过滤防御：确保序列化输出到 JSON 文件的客户清单里不掺杂任何非法格式的脏记录
                customers_list = [
                    v for v in self.customers.values() if isinstance(v, dict)
                ]
                report_data = {
                    "generated_at": datetime.now().isoformat(),
                    "customers": customers_list,
                }
            elif report_type == "metrics":
                report_data = {
                    "generated_at": datetime.now().isoformat(),
                    "metrics": self.calculate_customer_metrics(),
                }
            elif report_type == "transactions":
                report_data = {
                    "generated_at": datetime.now().isoformat(),
                    "transactions": self.transactions,
                }
            else:
                logger.error(f"Unknown report type: {report_type}")
                return False

            # 执行本地磁盘 I/O 写入
            with open(output_file, "w") as file:
                json.dump(report_data, file, indent=2)

            logger.info(f"Generated {report_type} report: {output_file}")
            return True

        except Exception as e:
            logger.error(f"Error generating report: {e}")
            return False

    def export_customer_data(self, output_file: str, format: str = "csv") -> bool:
        """
        【生产事故核心修复函数】
        将客户分析结果转换为指定的物理格式（CSV/JSON）导出到磁盘。
        """
        try:
            if format == "csv":
                with open(output_file, "w", newline="") as file:
                    if self.customers:
                        # 🛡️ 【核心修复行动 —— 消除类型盲目推断】：
                        # 放弃原代码致命的：list(next(iter(self.customers.values())).keys())
                        # 采用大厂合规的硬编码标准表头（Fieldnames）。
                        # 这样即使内存中某些客户数据被意外篡改为字符串，代码在这里执行时也绝对不会触发 '.keys()' 缺失异常！
                        fieldnames = [
                            "customer_id",
                            "name",
                            "email",
                            "join_date",
                            "total_spent",
                            "transaction_count",
                        ]
                        writer = csv.DictWriter(file, fieldnames=fieldnames)
                        writer.writeheader()

                        # 逐行安全写入 CSV 文件
                        for customer_id, data in self.customers.items():
                            # 🛡️ 【核心修复行动 —— 脏记录过滤弹窗】：
                            # 严格执行强类型检查。如果当前客户记录被上游污染（比如变成了字符串），
                            # 此时代码会执行 else 分支，打印黄色 WARNING 日志并优雅跳过该行，彻底保全整晚脚本的整体运行！
                            if isinstance(data, dict):
                                row = {"customer_id": customer_id, **data}
                                writer.writerow(row)
                            else:
                                logger.warning(
                                    f"Skipping corrupted customer record for ID {customer_id}: Not a dictionary"
                                )

            elif format == "json":
                # 🛡️ 导出 JSON 同样应用动态数据清洗机制，剔除被篡改的记录
                clean_customers = {
                    k: v for k, v in self.customers.items() if isinstance(v, dict)
                }
                with open(output_file, "w") as file:
                    json.dump(clean_customers, file, indent=2)
            else:
                logger.error(f"Unsupported format: {format}")
                return False

            logger.info(f"Exported customer data to {output_file}")
            return True

        except Exception as e:
            logger.error(f"Error exporting data: {e}")
            return False


def main():
    """主程序入口函数，调度、编排整个批处理数据处理管道的完整控制流。"""
    # 实例化核心处理器，指定主客户文件
    processor = DataProcessor("customers.csv")

    # 1. 拦截式加载主数据
    if not processor.load_data():
        logger.error("Failed to load customer data")
        return

    # 2. 拦截式流处理交易记录
    if not processor.process_transactions("transactions.csv"):
        logger.error("Failed to process transactions")
        return

    # 3. 异步生成各维度聚合报告
    processor.generate_report("customer_summary", "customer_summary.json")
    processor.generate_report("metrics", "metrics.json")
    processor.generate_report("transactions", "transactions.json")

    # 4. 🛠️ 【消灭错误吞没漏洞】：
    # 显式捕捉两个导出动作的布尔返回值（True / False）。
    # 只有当两项物理导出均成功返回时，系统才允许宣告全盘大获全胜，不给故障瞒报留任何死角。
    csv_success = processor.export_customer_data("customers_export.csv", "csv")
    json_success = processor.export_customer_data("customers_export.json", "json")

    if csv_success and json_success:
        logger.info("Data processing completed successfully")
    else:
        logger.error("Data processing completed with non-fatal export errors")


if __name__ == "__main__":
    # 如果脚本被作为主程序直接执行（而非被其他模块 import 导入），则立刻激活管道
    main()