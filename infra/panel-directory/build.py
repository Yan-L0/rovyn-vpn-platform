"""Adapt only the UsersController and Users table in Remnawave 3.4.8."""
from pathlib import Path
import sys
import hashlib

src, out = map(Path, sys.argv[1:])
here = Path(__file__).parent
out.mkdir(exist_ok=True)

def replace(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Unsupported panel build at {old[:50]}")
    return source.replace(old, new)

backend = (src / 'dist/app.js').read_text()
marker = 'users_controller_ts_decorate([Endpoint({command:ia,httpCode:ct.HttpStatus.CREATED,type:P7})'
backend = replace(backend, marker, (here / 'controller.js').read_text() + marker)
(out / 'app.js').write_text(backend)
asset = src / 'frontend/assets/index-gQWrervg.js'
js = replace(asset.read_text(), 'function D0(){', (here / 'frontend.js').read_text() + 'function D0(){')
js = replace(js, 'Vv();let{data:p,isError:m,isFetching:h,isLoading:g,refetch:_}=Vre(',
             'Vv();const [search,setSearch]=(0,V.useState)("");let{data:p,isError:m,isFetching:h,isLoading:g,refetch:_}=useRovynDirectory(')
js = replace(js, 'rQueryParams:{refetchInterval:o.getIdsLength()===0&&Tf(25)}}),v=Dn',
             'rQueryParams:{refetchInterval:o.getIdsLength()===0&&Tf(25)}},search),v=Dn')
js = replace(js, 'header:r(`common.field.username`),Cell:({cell:e})=>(0,K.jsx)(g0,{user:e.row.original})',
             'header:"Владелец",Cell:rovynOwnerCell')
js = replace(js, 'minSize:150,maxSize:300,size:220,columnFilterModeOptions:[`contains`,`equals`,`startsWith`,`endsWith`],enableColumnFilterModes:!0,enableColumnFilter:!0},{accessorKey:`id`',
             'size:240,enableColumnFilter:false,enableSorting:false},{accessorKey:"rovynAccess",header:"Доступ",accessorFn:u=>u.rovynOwner?.access??"—",enableSorting:false,enableColumnFilter:false},{accessorKey:`id`')
anchor = '(0,K.jsx)(bK.Content,{children:(0,K.jsx)(kn,{table:v})})'
js = replace(js, anchor, '(0,K.jsxs)(bK.Content,{children:[(0,K.jsx)("input",{type:"search",maxLength:320,autoComplete:"off","aria-label":"Поиск владельца или устройства",placeholder:"Имя, Telegram ID, почта или устройство",style:{width:"min(100%, 380px)",padding:8,marginBottom:8},value:search,onChange:event=>{setSearch(event.target.value);v.setPageIndex(0);v.resetRowSelection()}}),(0,K.jsx)(kn,{table:v})]})')
# Pass private labels down as display props, outside the editable form payload.
js = replace(js, 'Oue=sk.create(e=>{let{userId:t}=e,',
             'Oue=sk.create(e=>{let{userId:t}=e,ownerQuery=useRovynDirectory({query:{start:0,size:1,filters:[{id:"id",value:String(t)}]}}, ""),owner=ownerQuery.data?.users[0]?.rovynOwner,')
js = replace(js, 'title:i?.username??n(`view-user-modal.widget.edit-user-headline`)',
             'title:owner?[owner.name,owner.access].filter(Boolean).join(" · "):i?.username??n(`view-user-modal.widget.edit-user-headline`)')
js = replace(js, '(0,K.jsx)(Due,{userId:t})', '(0,K.jsx)(Due,{userId:t,owner})')
assert js.count('(0,K.jsx)(Z7,{cardVariants:o9,form:c,motionWrapper:r9})') == 2
js = js.replace('(0,K.jsx)(Z7,{cardVariants:o9,form:c,motionWrapper:r9})',
             '(0,K.jsx)(Z7,{cardVariants:o9,form:c,motionWrapper:r9,owner:e.owner})')
start = js.index('function Z7(e)')
end = js.index('function Q7(', start)
contact = js[start:end]
contact = replace(contact, '(0,K.jsx)(Ce,{allowDecimal:', 'e.owner?(0,K.jsx)(yt,{label:"Telegram ID",readOnly:true,value:e.owner.telegram.join(", ")||"—"}):(0,K.jsx)(Ce,{allowDecimal:')
contact = replace(contact, '(0,K.jsx)(yt,{label:`Email`,', 'e.owner?(0,K.jsx)(yt,{label:"Email",readOnly:true,value:e.owner.email.join(", ")||"—"}):(0,K.jsx)(yt,{label:`Email`,')
js = js[:start] + contact + js[end:]
(out / 'rovyn-users.js').write_text(js)
index = (src / 'frontend/index.html').read_text()
(out / 'index.html').write_text(replace(index, '/assets/' + asset.name, '/assets/rovyn-users.js?v=' + hashlib.sha256(js.encode()).hexdigest()[:12]))
