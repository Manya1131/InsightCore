import os
import sys
# ensure inner package path is available
sys.path.append(os.path.join(os.getcwd(), 'insightcore'))

from agents.report_generator import ReportGeneratorAgent

if __name__ == '__main__':
    r = ReportGeneratorAgent()
    out = r.generate_report('bella vita perfume')
    print('Generated:', out)
