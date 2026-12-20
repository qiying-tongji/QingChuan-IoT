from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QComboBox,QDateEdit,QLineEdit,QDialogButtonBox)
from PySide6.QtCore import QDate

def choose(parent):
    parent.flush()
    runs=parent.archive.list_runs()
    if not runs:
        parent.note='尚无完整记录，请先启动回放';parent.update();return
    dlg=QDialog(parent);dlg.setWindowTitle('历史批次与采集日期');dlg.setMinimumWidth(610)
    dlg.setStyleSheet("""QDialog{background:#051a2d} QLabel{color:#cee8ff}
      QWidget{font:15px 'Microsoft YaHei UI'} QComboBox,QLineEdit,QDateEdit,QPushButton{background:#123552;color:white;padding:8px;border:1px solid #387394;border-radius:5px}
      QPushButton:hover{background:#146e94} QAbstractItemView{background:#102e45;color:white;selection-background-color:#007fc0}""")
    box=QVBoxLayout(dlg);box.setSpacing(14);box.setContentsMargins(26,24,26,24)
    box.addWidget(QLabel('接收批次    /    本机保存时间 · 已收组数'))
    combo=QComboBox()
    for _,name,when,total,count,*_ in runs: combo.addItem(f'{name}     {when}     {count:,} / {total:,}')
    box.addWidget(combo)
    name=QLineEdit();name.setMaxLength(20)
    box.addWidget(QLabel('批次名称（可修改）'));box.addWidget(name)
    dates=QHBoxLayout();lo=QDateEdit();hi=QDateEdit()
    for widget in (lo,hi):
        widget.setDisplayFormat('yyyy-MM-dd');widget.setCalendarPopup(True)
    dates.addWidget(lo);dates.addWidget(QLabel(' 至 '));dates.addWidget(hi)
    box.addWidget(QLabel('原始采集日期    /    包含首日和末日'));box.addLayout(dates)
    hint=QLabel();box.addWidget(hint)
    buttons=QHBoxLayout();reset=QPushButton('全部日期');cancel=QPushButton('取消');apply=QPushButton('查看记录')
    buttons.addWidget(reset);buttons.addStretch();buttons.addWidget(cancel);buttons.addWidget(apply);box.addLayout(buttons)
    def qd(s):return QDate.fromString(s[:10],'yyyy-MM-dd')
    def fill():
        r=runs[combo.currentIndex()]
        for w,s in [(lo,r[5]),(hi,r[6])]:
            w.setDateRange(qd(r[5]),qd(r[6]));w.setDate(qd(s))
        hint.setText(f'可选范围    {r[5][:10]}   —   {r[6][:10]}')
    def select():
        fill();name.setText(runs[combo.currentIndex()][1])
    combo.currentIndexChanged.connect(select);reset.clicked.connect(fill);cancel.clicked.connect(dlg.reject)
    sel=parent.selection
    if sel:
        combo.setCurrentIndex(next((i for i,r in enumerate(runs) if r[0]==sel[0]),0))
    select()
    if sel:lo.setDate(qd(sel[2]));hi.setDate(qd(sel[3]))
    def done():
        key=runs[combo.currentIndex()][0];label=name.text().strip()
        if hi.date()<lo.date() or not label:
            hint.setText('请检查日期顺序和批次名称');return
        start,end=[w.date().toString('yyyy-MM-dd') for w in (lo,hi)]
        rows=parent.archive.read(key,start,end)
        if not rows:hint.setText('日期范围内没有记录，请重新选择');return
        parent.archive.rename(key,label)
        parent.show_archive(key,label,start,end,rows)
        dlg.accept()
    apply.clicked.connect(done);dlg.exec()
