import sys, runpy
sys.argv = ['scene.py', '--'] + sys.argv[1:]
runpy.run_path('/home/claude/render/scene.py', run_name='__main__')
