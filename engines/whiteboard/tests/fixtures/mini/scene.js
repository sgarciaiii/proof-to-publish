S.hold(6);
S.art('camera', {cx: 620, cy: 500, w: 560});
S.text('door', {cx: 1340, cy: 500, size: 90});
S.draw('camera', T('camera'), T('door') - 0.1);
S.draw('door', T('door'), T.end() + 1);
S.subscribe(T.end() + 1.1);
