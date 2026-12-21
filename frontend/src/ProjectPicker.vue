<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { Check, ChevronDown, FolderOpen, Search } from 'lucide-vue-next'
import { interfaceLanguage } from './i18n'
const props=defineProps({projects:Array,selected:String})
const emit=defineEmits(['choose'])
const trigger=ref(),panel=ref(),input=ref(),open=ref(false),query=ref(''),active=ref(0),position=ref({})
const en=computed(()=>interfaceLanguage.value==='en')
const current=computed(()=>props.projects.find(p=>p.id===props.selected))
const normalize=s=>String(s||'').normalize('NFKC').toLowerCase().replace(/\s+/g,'')
const matches=computed(()=>props.projects.filter(p=>[p.name,p.product_model].some(v=>normalize(v).includes(normalize(query.value)))))
function place(){
 const r=trigger.value.getBoundingClientRect(),width=Math.min(Math.max(r.width,460),innerWidth-16)
 const below=innerHeight-r.bottom-12,above=r.top-12,up=below<200&&above>below
 position.value={width:width+'px',left:Math.max(8,Math.min(r.left,innerWidth-width-8))+'px',maxHeight:Math.min(390,up?above:below)+'px',...(up?{bottom:innerHeight-r.top+4+'px'}:{top:r.bottom+4+'px'})}
}
function outside(e){if(!panel.value?.contains(e.target)&&!trigger.value?.contains(e.target))close()}
function close(focus=false){open.value=false;if(focus)trigger.value?.focus()}
function reveal(){nextTick(()=>panel.value?.querySelector('.highlight')?.scrollIntoView({block:'nearest'}))}
async function show(){
 if(open.value)return close()
 query.value='';await nextTick()
 active.value=Math.max(0,matches.value.findIndex(p=>p.id===props.selected))
 open.value=true;place();await nextTick();input.value?.focus();reveal()
}
function choose(p){if(!p)return;close(true);emit('choose',p.id)}
function key(e){
 if(e.isComposing)return
 if(e.key==='Escape'){e.preventDefault();close(true)}
 if(e.key==='Tab')close(true)
 if(e.key==='Enter'){e.preventDefault();choose(matches.value[active.value])}
 if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();active.value=Math.max(0,Math.min(matches.value.length-1,active.value+(e.key==='ArrowDown'?1:-1)));reveal()}
}
function listen(on){const fn=on?'addEventListener':'removeEventListener';document[fn]('pointerdown',outside);window[fn]('resize',place);window[fn]('scroll',place,true)}
watch(open,listen);watch(query,()=>{active.value=0;reveal()});onBeforeUnmount(()=>listen(false))
</script>
<template>
<button id="project-switch" ref="trigger" class="project-picker-trigger" type="button" :data-project-id="selected" :title="current?.name" aria-haspopup="listbox" :aria-expanded="open" @click="show" @keydown.down.prevent="show">
<FolderOpen :size="17"/><span>{{current?.name || (en?'No active project':'尚未进入项目')}}</span><ChevronDown :size="15"/>
</button>
<Teleport to="body"><div v-if="open" ref="panel" class="project-picker-menu" :style="position">
<div class="project-picker-search"><Search :size="17"/><input ref="input" v-model="query" role="combobox" aria-expanded="true" aria-controls="project-options" aria-autocomplete="list" :aria-activedescendant="matches[active]?'project-opt-'+matches[active].id:undefined" :placeholder="en?'Search by project name or model':'搜索项目名称或型号'" :aria-label="en?'Search projects':'搜索项目'" @keydown="key"/></div>
<div role="listbox" id="project-options" :aria-label="en?'Projects':'项目列表'"><button v-for="(p,i) in matches" :id="'project-opt-'+p.id" :key="p.id" :data-project-id="p.id" role="option" type="button" tabindex="-1" :aria-selected="p.id===selected" :title="p.name" :class="{highlight:i===active}" @pointermove="active=i" @click="choose(p)">
<span><strong>{{p.name}}</strong><small v-if="p.product_model">{{p.product_model}}</small></span><Check v-if="p.id===selected" :size="17"/></button></div>
<p v-if="!matches.length" role="status">{{en?'No matching projects':'没有匹配的项目'}}</p>
</div></Teleport>
</template>
<style scoped>
.project-picker-trigger,.project-picker-menu button{display:flex;align-items:center;gap:9px;width:100%;min-width:0;text-align:left;color:#253853;font-weight:600}
.project-picker-trigger{padding:0 11px;height:43px;background:#f6f8fc;border:1px solid #d8e1ee;border-radius:10px;flex-shrink:0}
.project-picker-trigger span,.project-picker-menu strong,.project-picker-menu small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;display:block}
.project-picker-trigger span,.project-picker-menu button span{min-width:0;flex:1}.project-picker-trigger svg,.project-picker-menu svg{flex:none}
.project-picker-menu{position:fixed;z-index:9000;box-sizing:border-box;display:flex;flex-direction:column;padding:8px;border:1px solid #d9e2ef;border-radius:13px;background:white;box-shadow:0 12px 38px #1a33542b}
.project-picker-search{display:flex;align-items:center;gap:8px;padding:0 9px;background:#f4f7fc;border-radius:8px;color:#546781}
.project-picker-search input{background:transparent;border:0;box-shadow:none;margin:0;width:100%;min-width:0;padding:10px 0}
.project-picker-menu [role=listbox]{overflow:auto;min-height:0;margin-top:5px}.project-picker-menu button{background:white;border:0;border-radius:7px;padding:9px 10px}.project-picker-menu .highlight{background:#f1f5fc}.project-picker-menu [aria-selected=true]{color:#264ab2;background:#edf2ff}.project-picker-menu small{font-weight:400;color:#536784}.project-picker-menu p{padding:6px 10px}
</style>
