"""从命令行运行精确推断和约束示例。"""

import argparse
import json
from . import alliance, demo

CASES = {**demo.CASES,**alliance.CASES}

def main():
    parser = argparse.ArgumentParser(description='布尔逻辑与精确概率推断示例')
    parser.add_argument('workflow',choices=CASES)
    print(json.dumps(CASES[parser.parse_args().workflow](),ensure_ascii=False,sort_keys=True))

if __name__ == '__main__':
    main()
