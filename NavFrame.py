import re, json, pywikibot
from pywikibot import textlib, pagegenerators

CLASS_PATTERN = re.compile(r'''class\s*=\s*?["']?((?:[^"'=>](?!\=))+)["' ]''')
STYLES_PATTERN = re.compile(r'''style\s*=\s*["']?((?:[^"'=>](?!\=))+)["' ]''')

def save(site, page, func = lambda x:x, summary:str = "", max_retry_times:int = 3, **kargs) -> bool:
    if page.exists() and page.botMayEdit():
        original_text = page.text
    else:
      return False
    for _ in range(max_retry_times):
        try:
            page.text = func(original_text, **kargs)
            if page.text != original_text:
                page.save(summary, minor = True, bot=True)
                return True
            else:
                print("No difference.")
                return False
        except pywikibot.exceptions.EditConflictError:
            print(f"Warning! There is an edit conflict on page '{page.title()}'!", flush=True)
            original_text = page.get(force = True, get_redirect = False)
        except pywikibot.exceptions.LockedPageError:
            print(f"Warning! The edit attempt on page '{page.title()}' was disallowed because the page is protected!", flush=True)
            break
        except pywikibot.exceptions.AbuseFilterDisallowedError:
            print(f"Warning! The edit attempt on page '{page.title()}' was disallowed by the AbuseFilter!", flush=True)
            break
        except pywikibot.exceptions.SpamblacklistError:
            print(f"Warning! The edit attempt on page '{page.title()}' was disallowed by the SpamFilter because the edit add blacklisted URL!", flush=True)
            break
        except pywikibot.exceptions.TitleblacklistError:
            print(f"Warning! The edit attempt on page '{page.title()}' was disallowed because the title is blacklisted!", flush=True)
            break
        except pywikibot.exceptions.OtherPageSaveError as e:
            print(f"Warning! The edit attempt on page '{page.title()}' was disallowed due to {e}!", flush=True)
            break
    print(f"The attempt to edit the page '{page.title()}' was stopped because of the error.", flush=True)
    return False

def GetStyles(element):
    stylestext = STYLES_PATTERN.search(element)
    if stylestext is None:
        styles = {}
        extra_styles  = ""
    else:
        styles = {style[0].strip() : style[1].strip(";").strip() for style in (style.split(":", 1) for style in stylestext.group(1).split(";") if ":" in style)}
        extra_styles = "".join(["; " + style for style in stylestext.group(1).split(";") if ":" not in style])
    return styles, extra_styles

def ClassToStyles(element, table):
    classtext = CLASS_PATTERN.search(element)
    if classtext is None:
        return element
    classes = classtext.group(1).split()
    styles, extra_styles = GetStyles(element)
    targetclasses = table.keys()
    addclasses = []
    removeclasses = []
    for classname in targetclasses:
        if classname in classes:
            removeclasses.append(classname)
    if len(removeclasses) == 0:
        return element
    for classname in removeclasses:
        stylestable = table[classname]
        if "class" in stylestable:
            for classname in stylestable["class"].split():
                if classname not in addclasses:
                    addclasses.append(classname)
        styles = ChangeStyles(addstyles = stylestable, styles = styles, returnval = "table")
    return ChangeClass(ChangeStyles(element, styles = styles, returnval = "element", extra_styles = extra_styles), addclasses = addclasses, removeclasses = removeclasses, classes = classes).lstrip()

def ChangeClass(element, addclasses:list = None, removeclasses:list = None, classes:list = None):
    if classes is None:
        classtext = CLASS_PATTERN.search(element)
        if classtext is None:
            classes = []
        else:
            classes = classtext.group(1).split()
    if removeclasses is not None:
        for classname in removeclasses:
            if classname in classes:
                classes.remove(classname)
    if addclasses is not None:
        for classname in addclasses:
            if classname not in classes:
                classes.append(classname)
    if len(classes) > 0:
        newclasstext = f' class="{" ".join(classes)}"'
    else:
        newclasstext = ""
    element, num = re.subn(r''' *class\s*=\s*["']?((?:[^"'=>](?!\=))*)["' ]''', newclasstext, element)
    if num == 0 and len(classes) > 0:
        element += newclasstext
    return element.rstrip()

def ChangeStyles(element:str = "", addstyles:dict = None, removestyles:iter = None, styles:dict = None, returnval:str= "element", extra_styles:str = ""):
    if styles is None:
        stylestext = STYLES_PATTERN.search(element)
        if stylestext is None:
            styles = {}
        else:
            styles = {style[0].strip() : style[1].strip() for style in (style.split(":", 1) for style in stylestext.group(1).split(";") if ":" in style)}
    if removestyles is not None:
        for style in removestyles:
            if style in styles:
                del styles[style]
    newstyles = {}
    if addstyles is not None:
        for key, value in addstyles.items():
            if key in styles:
                if value is None:
                    del styles[key]
            elif value is not None and key != "class":
                newstyles[key] = value
    newstyles.update(styles)
    if returnval == "element":
        if len(newstyles) > 0:
            newstylestext = f' style="{"; ".join([f"{key}:{value}" for key, value in newstyles.items()])}{extra_styles}"'
        else:
            newstylestext = extra_styles
        element, num = re.subn(r''' *style\s*=\s*["']?((?:[^"'=>](?!\=))*)["' ]''', newstylestext, element)
        if num == 0 and len(styles) > 0:
            element += newstylestext
        return element.rstrip()
    elif returnval == "table":
        return newstyles
    else:
        raise ValueError(f"Unexpected value for 'returnval': {returnval}")

def Wrap(attr:str, string:str, wraptable:dict, attr_front = None):
    classtext = CLASS_PATTERN.search(attr)
    if classtext is None:
        return string
    classes = classtext.group(1).split()
    if "NavHead" not in classes:
        return string
    styles, _ = GetStyles(attr)
    if attr_front is not None:
        styles_front, _ = GetStyles(attr_front)
    else:
        styles_front = {}
    if ("text-align" in styles and styles["text-align"] != "left") or ("text-align" not in styles and styles_front.get("text-align") != "left"):
        return wraptable["NavHead"] % string
    else:
        return string

def pageprocess(text:str, table:dict, wraptable:dict, ignore_tags:str = None):
    def remove_ignore_tags(match):
        temp.append(match.group())
        return f"&#x2060;{len(temp)}&#x2060;"
    content = text
    if ignore_tags is not None:
        content = content.replace("&#x2060;", "")
        temp = []
        content = re.sub(rf"<({ignore_tags})(?: [^>\n/]*)?>[\s\S]*?</\1 *>", remove_ignore_tags, content, flags=re.IGNORECASE)
    content = re.sub(r"<!--[\s\S]*?-->", remove_ignore_tags, content)
    content = re.sub(rf"(?P<front><div +(?P<attr_front>[^>]+)>(?:(?!<div)[\s\S])*?)?<div +(?P<attr>[^>]+)>(?P<content>(?:(?!<div)[\s\S])*?)</div *>", \
    lambda match : f"{match.group("front") or ""}<div {ClassToStyles(match.group("attr").strip(), table)}>{Wrap(match.group("attr"), match.group("content"), wraptable, match.group("attr_front"))}</div>", content, flags=re.IGNORECASE)
    content = re.sub(rf"<div +([^>]+)>", lambda match : f"<div {ClassToStyles(match.group(1).strip(), table)}>", content, flags=re.IGNORECASE)
    if ignore_tags is not None:
        for i in range(len(temp)):
            content = content.replace(f"&#x2060;{i + 1}&#x2060;", temp[i], 1)
    return content

def main():
    site = pywikibot.Site("wikipedia:zh")
    try:
        config = json.loads(pywikibot.Page(site, "User:Twelephant-bot/task/8/config.json").text)
        if not config["Enable"]:
            print("Stop.")
            return
        table = config["table"]
        wraptable = config["wraptable"]
        ignore_tags = "|".join(config["ignore tags"])
        query = config["query"]
        namespaces = config["namespaces"]
        summary = config["summary"]
    except:
        print("Failed to load config.")
        return
    t = 0
    for ns in namespaces:
        if t == 100:
            break
        for page in pagegenerators.SearchPageGenerator(query, site=site, namespaces=ns, content=True):
            success = save(site, page, pageprocess, summary, table = table, wraptable=wraptable, ignore_tags = ignore_tags)
            if success:
                t += 1
                if t % 10 == 0:
                    break
                    try:
                        config = json.loads(pywikibot.Page(site, "User:Twelephant-bot/task/8/config.json").text)
                        if not config["Enable"]:
                            print("Stop.")
                            return
                        table = config["table"]
                        wraptable = config["wraptable"]
                        ignore_tags = "|".join(config["ignore tags"])
                        summary = config["summary"]
                    except:
                        print("Failed to load config.")
                        return
if __name__ == "__main__":
    main()
