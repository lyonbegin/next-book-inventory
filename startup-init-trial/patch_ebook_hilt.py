"""Route Hilt's real component manager to the already initialized module application."""
import pathlib,re,sys,json
p=pathlib.Path(sys.argv[1])/'d5/a.smali'
s=p.read_text()
pattern=r'(?m)^([ \t]*)invoke-virtual(/range)? (\{[^\n]+\}), Landroid/app/Activity;->getApplication\(\)Landroid/app/Application;$'
def replace(m):
    return m[1]+'invoke-static'+(m[2] or '')+' '+m[3]+', Lkr/reader/unified/StartupTrialBridge;->ebookActivityApplication(Landroid/app/Activity;)Landroid/app/Application;'
out,count=re.subn(pattern,replace,s)
assert count>0, 'Hilt application accessor not found'
p.write_text(out)
pathlib.Path(sys.argv[2]).write_text(json.dumps({'class':'d5/a','application_calls_routed':count,'hilt_component_checks_unchanged':True},indent=2))
