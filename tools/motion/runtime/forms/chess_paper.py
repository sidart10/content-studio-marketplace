"""Paper-cut chess choice: three review states, no generated imagery or typography."""
from pathlib import Path
import math


def from_spec(spec, params, ctx):
    texture = Path(ctx['root']) / 'workspace/1-Projects/PROJ-2026-07-youtube-content-system/assets/motion/series-ai-agents-kit/collage-sf/gen/ground-warm-v1-1080.png'
    squares = ''.join(f'<rect x="{190+c*88}" y="{730+r*66}" width="88" height="66" fill="{("#332e27" if (r+c)%2 else "#e9dec5")}"/>' for r in range(8) for c in range(8))
    ticks = ''.join(f'<path d="M {cx+math.sin(i*math.pi/30)*100:.2f} {490-math.cos(i*math.pi/30)*100:.2f} L {cx+math.sin(i*math.pi/30)*(87 if i%5==0 else 94):.2f} {490-math.cos(i*math.pi/30)*(87 if i%5==0 else 94):.2f}"/>' for cx in (365,715) for i in range(60))
    body = '''<div id="scene" data-layout-allow-overlap="true"><img id="paper" src="assets/paper.png"/>
<svg viewBox="0 0 1080 1920" width="1080" height="1920" aria-label="A hand passes a pile of pitch folders to choose a chess knight beneath a ticking chess clock">
<defs>
 <filter id="shadow" x="-40%" y="-40%" width="180%" height="180%"><feDropShadow dx="9" dy="18" stdDeviation="13" flood-color="#352919" flood-opacity=".34"/></filter>
 <pattern id="hatch" width="7" height="7" patternUnits="userSpaceOnUse"><path d="M0 7L7 0" stroke="#372f25" stroke-width=".8" opacity=".22"/></pattern>
 <pattern id="dots" width="5" height="5" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".7" fill="#251e18" opacity=".22"/></pattern>
 <linearGradient id="wood"><stop stop-color="#271e17"/><stop offset=".5" stop-color="#76563b"/><stop offset="1" stop-color="#33271e"/></linearGradient>
</defs>
<path d="M58 282L1001 232 1029 1340 72 1361Z" fill="#f1e7d1" opacity=".55"/>
<g filter="url(#shadow)"><path d="M163 702L913 695 932 1295 148 1302Z" fill="#b4976c"/><g>''' + squares + '''</g><rect x="190" y="730" width="704" height="528" fill="url(#dots)"/></g>
<g id="folders" filter="url(#shadow)">
<path d="M-80 762L112 716 144 747 401 696 502 1105 20 1218Z" fill="#8d7355" stroke="#69543e" stroke-width="3"/>
<path d="M-53 797L403 711 472 1056 19 1160Z" fill="#fbf6e9"/>
<path d="M-70 840L78 796 110 823 400 757 478 1149 5 1250Z" fill="#b29870" stroke="#7e674b" stroke-width="3"/>
<path d="M-46 858L397 774 455 1100 14 1206Z" fill="#eae0cb"/>
<g stroke="#837969" stroke-width="5" opacity=".55"><path d="M38 902L292 849M48 925L350 863M57 950L322 895M66 977L353 916"/></g>
<path d="M54 1113L42 1023 114 1060 158 985 237 1019 310 957 375 1038" fill="none" stroke="#8e3f30" stroke-width="9"/>
<path d="M-65 1161L452 1050 476 1163 0 1271Z" fill="#c4a77c"/>
<path d="M134 799L174 789 188 842 148 852Z" fill="#f4d23c" opacity=".72"/>
</g>
<g id="clock" filter="url(#shadow)">
<path d="M206 354L870 354Q902 354 911 390L926 620Q928 649 899 658L185 658Q159 652 162 625L174 393Q177 354 206 354Z" fill="url(#wood)" stroke="#ede0c5" stroke-width="8"/>
<path d="M295 344V324H422V344M655 344V315H781V344" fill="#403b33" stroke="#c4b8a2" stroke-width="8"/>
<circle cx="365" cy="490" r="121" fill="#e6ddc9" stroke="#191b18" stroke-width="15"/>
<circle cx="715" cy="490" r="121" fill="#e6ddc9" stroke="#191b18" stroke-width="15"/>
<g stroke="#292920" stroke-width="3">''' + ticks + '''</g>
<path d="M365 490L315 441M365 490L365 409M715 490L755 540M715 490L715 404" stroke="#272920" stroke-width="8" stroke-linecap="round"/>
<path id="second" d="M365 505L354 393" stroke="#b13827" stroke-width="4"/>
<circle cx="365" cy="490" r="9" fill="#292920"/><circle cx="715" cy="490" r="9" fill="#292920"/>
<path d="M359 379L377 379 377 411 368 416 359 405Z" fill="#b13827"/>
<path d="M195 607H890" stroke="#aa8560" stroke-width="3"/>
<path d="M186 375L890 375 903 634 180 634Z" fill="url(#dots)"/>
</g>
<ellipse id="piece-shadow" cx="690" cy="1108" rx="113" ry="25" fill="#2d241a" opacity=".24"/>
<g id="knight" filter="url(#shadow)">
<path d="M607 1115L780 1115 769 1082 750 1069Q744 999 776 956Q794 907 764 863L741 841 731 787 700 818 662 825 605 899 619 930 673 913 690 890Q691 950 646 988L638 1065 619 1080Z" fill="#ede4ce" stroke="#3b3329" stroke-width="5"/>
<path d="M741 841Q780 908 745 951Q706 1006 728 1065L651 1065Q652 1027 674 997Q724 948 714 868L684 883 660 904 621 918" fill="#b9a98a"/>
<path d="M722 823L741 841M735 855L750 871M744 880L755 898M748 906L758 925M744 934L752 946M733 956L741 966M721 978L729 987" stroke="#42392d" stroke-width="4"/>
<circle cx="677" cy="859" r="6" fill="#24231e"/>
<path d="M616 1094H773M642 1071H749" stroke="#70624c" stroke-width="5"/>
<path d="M607 1115L780 1115 769 1082 750 1069Q744 999 776 956Q794 907 764 863L741 841 731 787 700 818 662 825 605 899 619 930 673 913 690 890Q691 950 646 988L638 1065 619 1080Z" fill="url(#hatch)"/>
</g>
<g id="hand" filter="url(#shadow)">
<path d="M1133 1107L1007 1043Q964 1030 925 999L845 932Q822 915 797 927L757 955Q742 966 750 982Q756 994 773 989L811 972 845 1008 779 1035Q754 1044 765 1064Q770 1076 792 1071L855 1054 808 1082Q788 1095 799 1111Q807 1124 828 1114L876 1089 841 1122Q827 1137 840 1150Q851 1161 867 1149L901 1121Q958 1144 987 1176L1067 1234Z" fill="#d6b18a" stroke="#44372b" stroke-width="4"/>
<path d="M845 1008L884 1039M855 1054L891 1064M876 1089L905 1095M925 999Q929 1053 962 1080" fill="none" stroke="#8e6c4e" stroke-width="3"/>
<path d="M1021 1035L970 1170 1104 1262 1189 1098Z" fill="#282c2b" stroke="#ede4ce" stroke-width="9"/>
<path d="M1016 1048L977 1164" stroke="#b2a894" stroke-width="15"/>
</g></svg></div>'''
    css = '#scene{position:absolute;inset:0;transform-origin:540px 780px}#paper{position:absolute;width:1080px;height:1920px;object-fit:cover}svg{position:absolute;inset:0} '
    script = '''gsap.set("#hand",{x:220,y:70});
tl.to("#hand",{x:0,y:0,duration:1.6,ease:"power2.inOut"},.2);
tl.to("#folders",{x:-55,y:22,rotation:-4,svgOrigin:"200 1000",duration:.9,ease:"power2.inOut"},.7);
tl.to("#knight, #piece-shadow",{x:-88,y:-88,duration:1.3,ease:"power2.inOut"},2.05);
tl.to("#hand",{x:-88,y:-88,duration:1.3,ease:"power2.inOut"},2.05);
tl.to("#second",{rotation:24,svgOrigin:"365 490",duration:4,ease:"none"},0);
tl.to("#scene",{scale:1.01,duration:4,ease:"none"},0);'''
    return body, script, css, (), {'paper.png': texture}
