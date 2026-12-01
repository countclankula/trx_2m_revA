import sys, os, pcbnew
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules
b = pcbnew.LoadBoard(sys.argv[1])
rules.apply(b)
pcbnew.SaveBoard(sys.argv[1], b)
print('rules applied')
