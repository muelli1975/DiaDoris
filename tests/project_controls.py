"""Use the mapped dialog, real spinboxes, track canvases and preview meter."""
import copy
import ctypes
import json
import traceback
from unittest.mock import patch
from diadoris.app import MainWindow
from diadoris.dialogs import PropertiesDialog, ProjectDialog
from diadoris.titles import TitleEditor


def meter(window):
    m=window.meter
    m.set_levels([1.,.1])
    window.update_idletasks()
    _,top,_,height=window.preview.picture_rect()
    assert m.winfo_viewable() and m.clip==[True,False]
    labels={m.itemcget(i,"text"): i for i in m.find_all() if m.type(i)=="text"}
    assert m.find_all() and height>0
    for level in (0,-3,-6,-12,-18,-24,-36,-48,-60):
        item=labels[str(level)]
        x,y=m.coords(item)
        assert abs(y-(top-level*height/60))<=1
        left,above,right,below=m.bbox(item)
        assert left>=0 and above>=0 and right<=m.winfo_width() and below<=m.winfo_height(), (level,m.bbox(item))
    m.event_generate("<ButtonPress-1>",x=window.px(15),y=round(top))
    m.event_generate("<ButtonRelease-1>",x=window.px(15),y=round(top))
    assert m.clip==[False,False] and m.peaks==[-60.,-60.]


def click(window,row,column):
    table=window.table
    panel=table.canvas
    mid=sum(table.xs[column:column+2])/2
    table.scroll_x("moveto",max(0,(mid-panel.winfo_width()/2)/table.xs[-1]))
    panel.yview_moveto(max(0,(sum(table.ys[row:row+2])/2-panel.winfo_height()/2)/table.ys[-1]))
    window.update()
    x=round(mid-panel.canvasx(0))
    y=round(sum(table.ys[row:row+2])/2-panel.canvasy(0))
    assert 0<x<panel.winfo_width() and 0<y<panel.winfo_height(),(row,column,x,y,panel.winfo_geometry())
    assert abs(panel.canvasx(x)-table.header.canvasx(x))<=1
    assert table.cell(x,y)==(row,column)
    for edge,cols in [(table.xs[column],(column-1,column)),(table.xs[column+1],(column,column+1))]:
        a=round(edge-panel.canvasx(0))
        if 1<a<panel.winfo_width()-1:
            assert tuple(table.cell(a+j,y)[1] for j in (-1,1))==cols
    for seq in ("<ButtonPress-1>","<ButtonRelease-1>"):
        panel.event_generate(seq,x=x,y=y)
    window.update()
    return [x,y]


def check_editor(window,dialog,key,value):
    panel=dialog.scroll.canvas
    box=dialog.controls[key]
    def wheel(step):
        box.event_generate("<MouseWheel>",delta=step*120,x=3,y=4)
        dialog.update()
    def reveal():
        pos=box.winfo_rooty()-dialog.form.winfo_rooty()
        panel.yview_moveto(max(0,pos-5)/dialog.form.winfo_height())
        dialog.update()
    low,high,step=map(float,(box.cget("from"),box.cget("to"),box.cget("increment")))
    assert low==(.01 if key=="duration" else 0) and high==1e10 and step==.1
    box.focus_force()
    dialog.update()
    reveal()
    assert dialog.focus_get()==box and box.winfo_viewable()
    for before,direction,after in [(low,-1,low),(low,1,low+step),(high,1,high),(1.2,1,1.3),(1.2,-1,1.1)]:
        dialog.set(key,before)
        scroll=panel.yview()
        wheel(direction)
        actual=float(box.get())
        assert abs(actual-after)<1e-6 and panel.yview()==scroll,(key,before,direction,after,actual,scroll,panel.yview())
    box.event_generate("<KeyPress-space>")
    box.event_generate("<KeyRelease-space>")
    dialog.update()
    assert not window.playing
    dialog.set(key,value)
    accept,=[w for w in dialog.actions.winfo_children() if w.cget("text")==window.tr("Übernehmen","Apply")]
    accept.focus_force()
    dialog.update()
    assert dialog.focus_get()==accept
    was=box.get()
    wheel(-1)
    assert box.get()==was
    assert accept.bindtags().count("Standard04Keys")==1
    accept.event_generate("<KeyPress-Return>")


def limits(window,project):
    draft=copy.deepcopy(project)
    a,b=draft.slides
    b.resource=a.resource
    count=len(draft.resources)
    for key,value in (("duration",.8),("name","Test"),("swap",True)):
        editor=PropertiesDialog(draft,[a],"slides",window.tr,window)
        editor.set(key,value)
        editor.accept()
        assert editor.accepted
        if key!="swap":
            assert a.resource==b.resource and len(draft.resources)==count
    assert a.resource!=b.resource and len(draft.resources)==count+1
    assert draft.resource(a.resource).swap and not draft.resource(b.resource).swap
    for dialog,key,low,step in (
        (ProjectDialog(draft,window.tr,window),"default_duration",.01,.1),
        (TitleEditor(draft,draft.overlays[0].title,window.tr,window),"size",.1,1),
    ):
        try:
            dialog.geometry("800x560+5+5")
            dialog.deiconify()
            dialog.update()
            box=dialog.controls[key]
            panel=dialog.scroll.canvas
            pos=box.winfo_rooty()-dialog.form.winfo_rooty()
            panel.yview_moveto(max(0,pos-5)/dialog.form.winfo_height())
            box.focus_force()
            dialog.update()
            assert dialog.focus_get()==box and box.instate(["!disabled"])
            dialog.set(key,low)
            before=panel.yview()
            for direction,want in [("Down",low),("Up",low+step),("Down",low)]:
                box.event_generate("<KeyPress-"+direction+">")
                box.event_generate("<KeyRelease-"+direction+">")
                dialog.update()
                assert abs(float(box.get())-want)<1e-6,(key,box.get(),want)
            assert panel.yview()==before
            if key=="size":
                assert before!=(0.,1.)
                panel.yview_scroll(-1,"units")
                dialog.update()
                pos=panel.yview()
                box.event_generate("<MouseWheel>",delta=120,x=3,y=4)
                dialog.update()
                assert panel.yview()==pos and abs(float(box.get())-low-step)<1e-6
                dialog.text.focus_force()
                dialog.update()
                box.event_generate("<MouseWheel>",delta=-120,x=3,y=4)
                dialog.update()
                assert panel.yview()!=pos and abs(float(box.get())-low-step)<1e-6,(pos,panel.yview(),box.get())
        finally:
            dialog.destroy()


def exercise(project,source,folder,tracks,dpi,lang):
    name=f"{dpi}-{lang}"
    config=folder/name
    config.mkdir()
    settings=dict(language=lang,input_dir=str(folder),output_dir=str(config))
    (config/"settings.json").write_text(json.dumps(settings),encoding="utf-8")
    window=MainWindow(config)
    errors=[]
    def report(*exc):
        errors.append("".join(traceback.format_exception(*exc)))
    window.report_callback_exception=report
    edits=[]
    try:
        window.update()
        assert ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(window.winfo_id()))==dpi
        assert window.language==lang
        path=folder/(name+".dido")
        path.write_bytes(source.read_bytes())
        window.open_project(path=path)
        window.update()
        assert window.project==project
        meter(window)
        limits(window,project)
        assert not errors,errors
        expected=copy.deepcopy(project)
        for group,track in enumerate(tracks):
            for row in (0,1):
                obj=getattr(expected,track)[row]
                print("EDIT",name,row,track,flush=True)
                xy=click(window,row,group*3)
                assert window.selected_objects()==(track,[obj]),(track,row,window.selected_objects())
                key="duration" if group==0 else "hold"
                new=round(getattr(obj,key)+.1*(row+1),2)
                def drive():
                    dialog,=[w for w in window.winfo_children() if isinstance(w,PropertiesDialog)]
                    try:
                        check_editor(window,dialog,key,new)
                    except Exception:
                        errors.append(traceback.format_exc())
                    finally:
                        if dialog.winfo_exists():
                            dialog.destroy()
                window.after(180,drive)
                with patch.object(window,"remember",wraps=window.remember) as count:
                    window.timings()
                    window.update()
                    assert not errors,errors
                    assert count.call_count==1,count.call_count
                setattr(obj,key,new)
                assert window.project==expected,(track,row,getattr(window.project,track)[row],obj)
                edits.append([track,row,xy,new])
        assert window.save()
        window.open_project(path=path)
        window.update()
        assert window.project==expected and not errors and not window.dirty,errors
        print("PROJECT_CONTROLS",dpi,lang,edits,flush=True)
        (folder/(name+".json")).write_text(json.dumps(edits))
    finally:
        window.dirty=False
        window.close()
    assert json.loads((config/"settings.json").read_text(encoding="utf-8"))==settings
    print("SETTINGS ROUNDTRIP",dpi,lang,flush=True)
