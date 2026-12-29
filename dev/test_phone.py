# 휴대폰 화면(폭 600px 이하) 시험: python3 test_phone.py  (test_app.py 와 같은 가짜 데이터베이스)
import subprocess, sys, os, time, json, re, urllib.request
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE); SHOTS=os.environ.get('SHOTS','')
web=subprocess.Popen([sys.executable,'-m','http.server','8940','--bind','127.0.0.1','-d',ROOT],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
db=subprocess.Popen([sys.executable,os.path.join(HERE,'mockdb.py'),'8941']); time.sleep(1.2)
DBU='http://127.0.0.1:8941'; APP='http://127.0.0.1:8940/index.html'
CFG="window.HEARIM_CONFIG={apiKey:'x',authDomain:'x',databaseURL:'%s',projectId:'x'};"%DBU
STUB=open(os.path.join(HERE,'fbstub.js'),encoding='utf-8').read(); ok=True; errs=[]
def check(l,c,x=''):
    global ok; ok=ok and bool(c); print(('✔' if c else '✘'),l,x if not c else '',flush=True)
def dbget(p): return json.loads(urllib.request.urlopen(DBU+'/'+p+'.json?auth=teacher1').read())
def sib(c):
    v=dbget('polls/%s/meta/sib'%c) or []; return [v[k] for k in sorted(v)] if isinstance(v,dict) else v
def setup(ctx):
    ctx.route(re.compile(r'.*/config\.js(\?.*)?$'), lambda r: r.fulfill(body=CFG,content_type='application/javascript'))
    ctx.route(re.compile(r'https://www\.gstatic\.com/firebasejs/.*/firebase-app-compat\.js'), lambda r: r.fulfill(body=STUB,content_type='application/javascript'))
    ctx.route(re.compile(r'https://www\.gstatic\.com/firebasejs/.*/firebase-(auth|database)-compat\.js'), lambda r: r.fulfill(body='',content_type='application/javascript'))
try:
  with sync_playwright() as p:
    b=p.chromium.launch()
    def ph(w=390,h=844):
        C=b.new_context(viewport={'width':w,'height':h},has_touch=True); setup(C); C.grant_permissions(['clipboard-read','clipboard-write'],origin='http://127.0.0.1:8940'); g=C.new_page(); g.on('pageerror',lambda e: errs.append(str(e))); g.on('dialog',lambda d: d.accept()); return g
    t=ph(); W=t.wait_for_timeout
    V=lambda s: t.locator(s).first.is_visible()
    def shot(n):
        W(250); w=t.evaluate('document.documentElement.scrollWidth'); check('가로로 넘치지 않음: '+n, w<=t.viewport_size['width'], w)
        if SHOTS: t.screenshot(path=SHOTS+'/ph_%s.png'%n)
    tab=lambda k: (t.click('#tabbar [data-t=%s]'%k), W(500))
    t.goto(APP); W(600)
    check('로그인 전: 번호 칸과 로그인 단추 · 아래 메뉴 없음', V('#hc') and V('#lg') and not V('#tabbar')); shot('login')
    t.click('#lg'); W(600)
    check('로그인 뒤: 내 설문 칸 · 메뉴 다섯 개 · 만들기 칸은 숨음', V('#tabbar') and t.locator('#tabbar button').count()==5 and V('#pfl') and not V('#mpick') and not V('#hc') and not V('#mc'))
    tab('res'); check('설문이 없을 때 결과 칸 안내', '아직 만든 설문이 없어요' in t.inner_text('#pres')); tab('apply'); check('신청이 없을 때 안내','아직 신청 받기가 없어요' in t.inner_text('#papply'))
    # 설문 만들기
    tab('make'); check('만들기: 고르는 화면', V('#mpick') and not V('#mq') and t.locator('#mpick .mp:visible').count()==4); shot('pick')
    t.click('[data-k2=poll]'); W(200); check('1단계: 질문 칸만 · 아래 단추', V('#mq') and not V('#ml') and V('#mfn') and not V('#tabbar'))
    t.click('#mfn'); check('빈 질문이면 못 넘어감', '질문을 적어' in t.inner_text('#mm') and V('#mq'))
    t.fill('#mq','다음 시간에 하고 싶은 활동은?'); t.locator('#mo input').nth(0).fill('피구'); t.locator('#mo input').nth(1).fill('줄넘기')
    t.click('#qadd'); W(200); check('질문 더하기 → 앞 질문은 한 줄로 접힘', t.locator('.qb.fold').count()==1 and '하고 싶은 활동' in t.inner_text('.qb.fold') and t.locator('.qb.fold textarea:visible').count()==0)
    q2=t.locator('#qs .qb').nth(1); q2.locator('.q-q').fill('바라는 점은?'); shot('edit'); t.locator('.qb.fold .q-fd').click(); W(150)
    check('펼치기 → 그 질문이 열리고 다른 질문은 접힘', t.locator('#mq').is_visible() and not q2.locator('.q-q').is_visible())
    t.click('#mfn'); W(150); check('둘째 질문의 빈 보기 → 그 질문을 펼쳐 알려 줌', '질문 2' in t.inner_text('#mm') and q2.locator('.q-q').is_visible())
    q2.locator('.q-t1').check(); tab_hidden=not V('#tabbar'); t.click('#mfn'); W(200)
    check('2단계: 방식 칸', V('#mfl') and V('#mres') and V('#ml') and not q2.locator('.q-q').is_visible() and tab_hidden and '설문 만들기' in t.inner_text('#mfn')); shot('step2')
    t.fill('#ml','abc'); t.click('#mfn'); check('잘못된 주소 안내','https' in t.inner_text('#mm')); t.fill('#ml','')
    t.click('#mfb'); check('이전 → 쓰던 글 그대로', t.locator('#qs .qb').count()==2 and t.input_value('#mq').startswith('다음 시간')); t.click('#mfn'); t.click('#mfn'); W(1500)
    A=t.locator('.poll').first.get_attribute('data-code')
    check('만든 뒤 바로 QR 화면', V('.p-qr svg') and A in t.inner_text('#psend') and '만들었어요' in t.inner_text('#psend') and len(dbget('polls/%s/meta/sib'%A))==2); shot('send')
    t.click('#psc'); W(200); check('주소 복사', t.evaluate('navigator.clipboard.readText()').endswith('?p='+A)); t.click('#psb'); W(400)
    check('내 설문: 카드 하나 · 숫자 · QR 보내기/고치기/더 보기만', t.inner_text('#ps1')=='1' and t.locator('.poll:visible').count()==1 and t.locator('.poll .btn:visible').count()==3)
    # 참여자
    for i in (0,1,1):
        j=ph(); j.goto(APP+'?p='+A); j.wait_for_timeout(500); j.locator('.opt').nth(i).click(); j.fill('#jt','의견 %d'%i) if j.locator('#jt').count() else 0; j.click('#js'); j.wait_for_timeout(500); j.context.close()
    t.reload(); W(1200); check('답한 사람 수', '3' in t.inner_text('.poll .go')); shot('mine')
    t.click('.poll .go'); W(700); r=t.inner_text('#pres'); check('카드를 누르면 그 설문의 결과', V('#pres') and '피구' in r and '2명' in r and '의견' in r and '질문 1 / 2' in r, r); shot('res')
    j=ph(); j.goto(APP+'?p='+A); j.wait_for_timeout(500); j.locator('.opt').nth(0).click(); j.click('#js'); W(900); check('결과 칸 실시간', t.inner_text('.p-cnt b')=='4'); j.context.close()
    t.click('#prn'); W(700); check('다음 질문', '바라는 점' in t.inner_text('#prb') and t.is_disabled('#prn')); t.click('#pro'); W(800); check('이 질문 마감', dbget('polls/%s/meta/open'%sib(A)[1]) is False and '다시 받기' in t.inner_text('#pro')); t.click('#prp'); W(500)
    t.go_back(); W(500); check('휴대폰 뒤로 → 내 설문', V('#pfl') and not V('#pres'))
    # 더 보기
    t.click('.p-more'); W(200); check('더 보기: 마감·결과지·내려받기·지우기', V('.acts.on') and all(x in t.inner_text('.acts.on') for x in ('마감하기','결과지','답 내려받기','지우기'))); shot('more')
    t.mouse.click(195,60); W(200); check('바깥을 누르면 닫힘', not V('.acts.on'))
    t.click('.p-more'); t.click('.acts.on [data-act=open]'); W(1200); check('마감하기', '마감' in t.inner_text('.poll .tag') and t.inner_text('#ps1')=='0' and not V('#scrim')); t.click('.p-more'); t.click('.acts.on [data-act=open]'); W(1200)
    t.click('.p-more');
    with t.expect_download() as d: t.click('.acts.on [data-act=csv]')
    check('답 내려받기', d.value.suggested_filename.endswith('.csv'))
    # 고치기
    t.click('.poll [data-act=edit]'); W(700); check('고치기: 첫 질문이 펼쳐짐', V('#mq') and t.input_value('#mq').startswith('다음') and t.locator('.qb.fold').count()==1 and t.inner_text('#mfb')=='그만두기')
    t.fill('#mq','고친 질문'); t.click('#mfn'); t.click('#mfn'); W(1500); check('고친 뒤 내 설문으로 · 답은 그대로', V('#pfl') and '고친 질문' in t.inner_text('.poll') and len(dbget('polls/%s/votes'%A))==4)
    t.click('.poll [data-act=edit]'); W(500); t.click('#mfb'); W(300); check('그만두기 → 내 설문', V('#pfl')); tab('make'); check('그 뒤 만들기는 처음부터', V('#mpick'))
    # 쓰던 글을 두고 다른 칸에 다녀와도 남음
    t.click('[data-k2=quiz]'); W(200); check('퀴즈: 푸는 방식이 질문 앞에', t.locator('#mqz').bounding_box()['y']<t.locator('#mq').bounding_box()['y']); t.fill('#mq','줄넘기는 유산소 운동이다'); t.click('#mox'); t.go_back(); W(300); tab('make'); check('쓰던 퀴즈가 남아 있음', V('#mq') and t.input_value('#mq').startswith('줄넘기')); shot('quiz')
    t.click('#mfn'); check('정답을 안 고르면 막힘','정답' in t.inner_text('#mm')); t.select_option('#mans','0'); t.click('#mfn'); t.click('#mfn'); W(1500); Q=t.locator('.poll').first.get_attribute('data-code'); check('퀴즈 만들어짐', dbget('keys/%s'%Q)=={'a':0})
    t.click('#psr'); W(700); check('QR 화면에서 결과 보기', '유산소' in t.inner_text('#prb') and '정답 보이기' in t.inner_text('#prb')); t.click('#pra'); W(800); check('정답 보이기', dbget('polls/%s/meta/rev'%Q)==0 and '정답 숨기기' in t.inner_text('#prb'))
    t.select_option('#pres select',A); W(700); check('결과에서 다른 설문으로 바꾸기','고친 질문' in t.inner_text('#prb'))
    tab('mine'); t.click('#pfl [data-f=quiz]'); a=t.locator('.poll:visible').count()==1 and '유산소' in t.locator('.poll:visible').inner_text(); t.click('#pfl [data-f=poll]'); a=a and '고친 질문' in t.locator('.poll:visible').inner_text(); t.click('#pfl [data-f=all]'); check('설문·퀴즈 골라 보기', a and t.locator('.poll:visible').count()==2)
    # 붙여 넣기
    tab('make'); t.click('[data-k2=paste]'); W(200); check('붙여 넣어 만들기 칸이 바로 열림', V('#qpt')); t.fill('#qpt','1. 좋아하는 운동은?\n- 축구\n- 피구\n\n2. 바라는 점 (적어서 내기)'); t.click('#qpgo'); W(300); check('붙여 넣은 질문 2개', t.locator('#qs .qb').count()==2 and t.locator('.qb.fold').count()==1); shot('paste'); t.click('#mfb'); W(150); check('이전 → 고르는 화면', V('#mpick'))
    # 신청 받기
    t.click('[data-k2=apply]'); W(200); t.fill('#aq','겨울 놀이 연수 신청'); t.fill('#acap','1'); t.fill('#awl','2'); shot('apform'); t.click('#mfn'); t.click('#mfn'); W(1500); P=t.locator('.poll').first.get_attribute('data-code')
    check('신청 받기 만들고 QR', '신청을 받기 시작' in t.inner_text('#psend') and len(dbget('apply/%s/open'%P))==3)
    import random
    for i,nm in enumerate(['이나무','김하늘','윤새봄']):
        j=ph(); j.goto(APP+'?p='+P); j.wait_for_selector('#aps'); 
        for s,v in zip(j.locator('#jc input[type=text]:visible').all(),['햇살초','교사',nm]): s.fill(v)
        if j.locator('#jc input[type=tel]:visible').count(): j.locator('#jc input[type=tel]:visible').fill('01000000%03d'%i)
        for c in j.locator('#jc input[type=checkbox]:visible').all(): c.check()
        j.click('#aps'); j.wait_for_timeout(900)
        if i==0 and SHOTS: j.screenshot(path=SHOTS+'/ph_apdone.png')
        j.context.close()
    k=dbget('ainfo/%s'%P) or {}; check('신청 3명 들어옴', len(k)==3, k)
    t.click('#psr'); W(900); L=lambda: t.locator('#lrows .ap-r:visible').all_inner_texts(); x=L(); check('신청 칸: 확정만 먼저 보임', V('#papply') and len(x)==1 and '이나무' in x[0], x)
    t.click('#papply [data-v=w]'); x=L(); check('예비 보기', len(x)==2 and '김하늘' in x[0], x)
    t.click('#papply [data-v=ok]'); o=t.locator('#lrows .ap-r:visible [data-a=out]').first; o.click(); o.click(); W(1000); x=L(); check('빠짐 → 연락할 사람이 맨 위 · 전화 걸기 · 메뉴 숫자 1', '김하늘' in x[0] and '전화 걸기' in x[0] and t.inner_text('#tn')=='1', x); shot('apply')
    t.reload(); W(1300); check('새로 열어도 신청 칸과 메뉴 숫자 그대로', V('#papply') and t.inner_text('#tn')=='1')
    t.click('#lrows [data-a=done]'); W(900); check('연락 마침 → 숫자 사라짐 · 전화번호 지워짐', not V('#tn') and 'tel' not in dbget('ainfo/%s/n002'%P))
    t.click('#pape'); W(600); check('신청 고치기', V('#aq') and t.input_value('#aq').startswith('겨울')); t.fill('#aq','겨울 놀이 연수'); t.click('#mfn'); t.click('#mfn'); W(1500); check('고친 뒤 신청 칸', V('#papply') and dbget('polls/%s/meta/q'%P)=='겨울 놀이 연수')
    t.click('#papd'); t.click('#papd'); W(1500); check('신청 지우기 → 신청 정보까지 지워짐', not dbget('polls/%s'%P) and not dbget('apply/%s/s'%P) and '아직 신청 받기가 없어요' in t.inner_text('#papply'))
    # 설정
    tab('set'); shot('set'); t.click('#phelp'); check('사용 안내', V('#sheet .sheet')); t.keyboard.press('Escape'); t.click('#pj'); W(200); check('번호로 참여', V('#hc') and V('#pjb')); shot('join'); t.click('#pjb'); check('뒤로 → 설정', V('#pj'))
    # 넓은 화면으로 바꾸면 예전 모양
    tab('mine'); t.set_viewport_size({'width':1100,'height':900}); W(300); check('넓은 화면: 아래 메뉴 없이 예전처럼 한꺼번에', not V('#tabbar') and V('#hc') and V('#mc') and V('#tb0') and t.locator('.ph:visible').count()==0 and t.locator('.poll').first.locator('.btn:visible').count()==7); 
    if SHOTS: t.screenshot(path=SHOTS+'/wide.png')
    t.set_viewport_size({'width':320,'height':640}); W(300)
    for k in ('mine','make','res','set'): tab(k); shot('320_'+k)
    tab('mine'); t.click('.p-more >> nth=0'); d=t.locator('.acts.on [data-act=del]'); d.click(); d.click(); W(1500); check('지우기', t.locator('.poll').count()==1)
    tab('set'); t.click('#plo'); W(400); check('로그아웃 → 로그인 화면', V('#lg') and not V('#tabbar'))
    D=ph(); D.goto(APP+'?demo'); D.wait_for_timeout(1500); check('미리보기(?demo)도 휴대폰 화면', D.locator('#tabbar').is_visible() and D.locator('.poll:visible').count()>0)
    if SHOTS: D.screenshot(path=SHOTS+'/ph_demo.png')
    check('화면 오류 없음', not errs, errs[:3])
finally: web.terminate(); db.terminate()
print('결과:', '모두 통과' if ok else '실패 있음')
