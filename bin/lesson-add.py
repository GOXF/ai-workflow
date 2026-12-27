#!/usr/bin/env python3
"""按参数拼出一条标准格式的教训，追加到教训收件箱（2026-12-07 加，格式见 lessons/README.md）。
标准行：- [ ] 日期 北京 · <工具>/<账号> · 纠正或踩坑 · 现象 · 原因 · 适用情形 · 把握 · 建议
用法：
  python3 bin/lesson-add.py --who Hark/<账号> --kind 踩坑 --what 现象 --why 原因 \\
      --when 适用情形 --sure "中：只见一次" --suggest "onboarding【Hark】沙箱资源" [--dry-run]
日期默认北京时间当前时刻（--date 可改，如 "2026-12-07 11:30"）。
收件箱默认正本机 /root/ops/LESSONS.md：在副本机（/root/ops 有 README-正本在*.md 标记）上跑，写进本机 outbox，
由正本机 bin/outbox-pull.py 定时收进正本（见 bin/privappend.py，2026-12-27 改）；同一条（去掉日期后相同）不重复追加。
环境变量 LESSONS_FILE 可改成直接写某个文件（测试用，不分正本副本、不去重）。--dry-run 只打印、不写。
不记密码、令牌、IP 等私密值（收件箱虽私有，处理后要搬进公开归档）。"""
import argparse, datetime, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import privappend

DEFAULT = os.path.join(os.environ.get('AIW_OPS', '/root/ops'), 'LESSONS.md')
BJ = datetime.timezone(datetime.timedelta(hours=8))


def clean(name, v):
    v = ' '.join((v or '').split())  # 换行、多空格并成一个空格，保证一条一行
    v = v.replace(' · ', '，').replace('·', '，')  # 栏内不能出现分隔符
    if not v:
        raise ValueError('%s 不能为空' % name)
    return v


def build(a, now=None):
    if a.kind not in ('纠正', '踩坑'):
        raise ValueError('--kind 只能是「纠正」或「踩坑」')
    sure = clean('--sure', a.sure)
    if sure[0] not in '高中低':
        raise ValueError('--sure 要以 高/中/低 开头，如「中：只见一次」')
    date = a.date or (now or datetime.datetime.now(BJ)).strftime('%Y-%m-%d %H:%M')
    cols = [date + ' 北京', clean('--who', a.who), a.kind, clean('--what', a.what), clean('--why', a.why),
            clean('--when', a.when), sure, clean('--suggest', a.suggest)]
    return '- [ ] ' + ' · '.join(cols)


def append(path, line):
    pre = ''
    if os.path.exists(path) and os.path.getsize(path):
        with open(path, 'rb') as f:
            f.seek(-1, 2)
            if f.read(1) != b'\n':
                pre = '\n'
    with open(path, 'a', encoding='utf-8') as f:
        f.write(pre + line + '\n')


def main(argv=None):
    ap = argparse.ArgumentParser(description='追加一条标准格式的教训到收件箱')
    ap.add_argument('--who', required=True, help='<工具>/<账号>，如 Hark/<登录账号>')
    ap.add_argument('--kind', required=True, help='纠正 或 踩坑')
    ap.add_argument('--what', required=True, help='现象（反例以「反例：<哪份哪条>」开头）')
    ap.add_argument('--why', required=True, help='原因')
    ap.add_argument('--when', required=True, help='适用情形（情形的形状，不写具体事实）')
    ap.add_argument('--sure', required=True, help='把握：高/中/低 + 一句理由')
    ap.add_argument('--suggest', required=True, help='建议：落在哪份文件哪一节或哪个脚本；证据不够写「不升格」')
    ap.add_argument('--date', help='默认北京时间现在，格式 YYYY-MM-DD HH:MM')
    ap.add_argument('--dry-run', action='store_true', help='只打印，不写文件')
    a = ap.parse_args(argv)
    try:
        line = build(a)
    except ValueError as e:
        print('✖ ' + str(e)); return 2
    path = os.environ.get('LESSONS_FILE')
    print(line)
    if a.dry_run:
        print('（--dry-run，未写入 %s）' % (path or DEFAULT)); return 0
    if path:
        append(path, line)
        print('✔ 已追加到 %s' % path); return 0
    st, where = privappend.append('LESSONS.md', line)
    print({'added': '✔ 已追加到 %s',
           'dup': '✔ 收件箱 %s 里已有同一条，没重复追加',
           'queued': '✔ 本机不是正本机，已排进 %s，正本机约 10 分钟内收进正本 LESSONS.md',
           'queued-dup': '✔ 本机不是正本机，%s 里已排过同一条，没重复追加'}[st] % where)
    return 0


if __name__ == '__main__':
    sys.exit(main())
