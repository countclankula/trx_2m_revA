import re
from PIL import Image
src=open('/home/claude/fw/src/font5x7.h').read()
nums=[int(x,16) for x in re.findall(r'0x[0-9A-Fa-f]{2}', src.split('{',1)[1])]
font=[nums[i*5:i*5+5] for i in range(95)]
W=H=128; fb=[[0]*W for _ in range(H)]
def px(x,y,on):
    if 0<=x<W and 0<=y<H: fb[y][x]=on
def fill(x,y,w,h,on):
    for j in range(h):
        for i in range(w): px(x+i,y+j,on)
def text(x,y,s,sc=1,inv=0):
    for ch in s:
        g=font[ord(ch)-32]
        for col in range(6):
            bits=g[col] if col<5 else 0
            for row in range(8):
                on=((bits>>row)&1)^inv
                for a in range(sc):
                    for b in range(sc): px(x+col*sc+a,y+row*sc+b,on)
        x+=6*sc
# same layout as radio.c draw(), receiving USB on 145.050.00, 100 Hz step
text(0,0,"USB 2.4k")
text(4,16,"145.050.00",2)
x=4+(9-1)*12; fill(x,33,10,2,1)
text(0,42,"S"); fill(22,43,58,6,1)
text(0,58,"Vol 50%  WPM 18"); text(0,70,"RF 30dB  Drv 70%")
text(0,90,"MODE hold: menu"); text(0,112,"Bat 11.6V")
img=Image.new('RGB',(W,H))
for y in range(H):
    for x in range(W):
        img.putpixel((x,y),(28,30,32) if fb[y][x] else (196,200,196))
img.resize((512,512),Image.NEAREST).save('lcd.png')
