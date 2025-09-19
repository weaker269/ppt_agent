#!/bin/bash

# PPT-Agent 测试运行脚本

set -e

echo "🧪 运行 PPT-Agent 测试套件..."

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 函数：打印带颜色的消息
print_message() {
    echo -e "${2}${1}${NC}"
}

# 检查 Python 环境
if ! command -v python &> /dev/null; then
    print_message "❌ Python 未安装" $RED
    exit 1
fi

# 检查 pytest 是否安装
if ! python -c "import pytest" 2>/dev/null; then
    print_message "📦 安装测试依赖..." $YELLOW
    pip install -r requirements-dev.txt
fi

# 创建测试报告目录
mkdir -p reports/test-results reports/coverage

# 设置环境变量
export PYTHONPATH="${PYTHONPATH}:$(pwd)"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1

# 解析命令行参数
TEST_TYPE=${1:-"all"}
COVERAGE=${2:-"true"}
VERBOSE=${3:-"false"}

case $TEST_TYPE in
    "unit")
        TEST_PATH="tests/unit"
        MARKERS="-m unit"
        print_message "🔬 运行单元测试..." $BLUE
        ;;
    "integration")
        TEST_PATH="tests/integration"
        MARKERS="-m integration"
        print_message "🔗 运行集成测试..." $BLUE
        ;;
    "performance")
        TEST_PATH="tests/integration/test_performance.py"
        MARKERS="-m performance"
        print_message "⚡ 运行性能测试..." $BLUE
        ;;
    "api")
        TEST_PATH="tests/unit/api"
        MARKERS="-m api"
        print_message "🌐 运行 API 测试..." $BLUE
        ;;
    "service")
        TEST_PATH="tests/unit/services"
        MARKERS="-m service"
        print_message "⚙️  运行服务测试..." $BLUE
        ;;
    "provider")
        TEST_PATH="tests/unit/providers"
        MARKERS="-m provider"
        print_message "🔌 运行提供商测试..." $BLUE
        ;;
    "smoke")
        MARKERS="-m smoke"
        TEST_PATH="tests"
        print_message "💨 运行冒烟测试..." $BLUE
        ;;
    "all")
        TEST_PATH="tests"
        MARKERS=""
        print_message "🎯 运行全部测试..." $BLUE
        ;;
    *)
        print_message "❌ 无效的测试类型: $TEST_TYPE" $RED
        echo "可用类型: unit, integration, performance, api, service, provider, smoke, all"
        exit 1
        ;;
esac

# 构建 pytest 命令
PYTEST_CMD="python -m pytest $TEST_PATH $MARKERS"

# 添加详细输出
if [ "$VERBOSE" = "true" ]; then
    PYTEST_CMD="$PYTEST_CMD -v"
else
    PYTEST_CMD="$PYTEST_CMD -q"
fi

# 添加覆盖率选项
if [ "$COVERAGE" = "true" ] && [ "$TEST_TYPE" != "performance" ]; then
    PYTEST_CMD="$PYTEST_CMD --cov=src --cov-report=term-missing --cov-report=html:reports/coverage --cov-report=xml:reports/coverage/coverage.xml"
fi

# 添加 JUnit XML 报告
PYTEST_CMD="$PYTEST_CMD --junitxml=reports/test-results/junit.xml"

# 添加测试结果输出
PYTEST_CMD="$PYTEST_CMD --tb=short"

print_message "📋 执行命令: $PYTEST_CMD" $YELLOW

# 运行测试
if eval $PYTEST_CMD; then
    print_message "✅ 测试通过！" $GREEN

    # 显示覆盖率摘要
    if [ "$COVERAGE" = "true" ] && [ "$TEST_TYPE" != "performance" ]; then
        echo ""
        print_message "📊 覆盖率报告已生成:" $BLUE
        echo "  - HTML: reports/coverage/index.html"
        echo "  - XML: reports/coverage/coverage.xml"
    fi

    # 显示测试报告
    echo ""
    print_message "📋 测试报告已生成:" $BLUE
    echo "  - JUnit XML: reports/test-results/junit.xml"

else
    EXIT_CODE=$?
    print_message "❌ 测试失败！" $RED

    echo ""
    print_message "🔍 查看详细错误信息:" $YELLOW
    echo "  - 增加详细输出: $0 $TEST_TYPE $COVERAGE true"
    echo "  - 查看特定测试: python -m pytest tests/path/to/test.py::test_name -v"

    exit $EXIT_CODE
fi

echo ""
print_message "🎉 测试完成！" $GREEN