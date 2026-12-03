"""Three document formats rendered from one immutable research snapshot."""
import html
import io
import os
import zipfile
import base64
from pathlib import Path
from xml.sax.saxutils import escape


def chart_png(chart):
    try:
        from PIL import Image,ImageDraw,ImageFont
    except ImportError as exc:raise ValueError('차트 출력에는 requirements-export.txt 설치가 필요합니다.')from exc
    labels,values=chart['labels'],chart['values']
    image=Image.new('RGB',(1200,600),'white');draw=ImageDraw.Draw(image)
    candidates=[os.environ.get('KOTRA_REPORT_FONT',''),'C:/Windows/Fonts/malgun.ttf','/usr/share/fonts/truetype/nanum/NanumGothic.ttf']
    font_path=next((p for p in candidates if p and Path(p).is_file()),None)
    if not font_path:raise ValueError('차트용 한글 폰트 경로를 KOTRA_REPORT_FONT로 설정하세요.')
    font=ImageFont.truetype(font_path,26)
    if chart.get('kind')=='map':
        points=chart['points'];west=min(p['longitude']for p in points);east=max(p['longitude']for p in points);south=min(p['latitude']for p in points);north=max(p['latitude']for p in points)
        pad_x=max(.02,(east-west)*.2);pad_y=max(.02,(north-south)*.2);west-=pad_x;east+=pad_x;south-=pad_y;north+=pad_y
        draw.rectangle((90,35,720,525),outline='#bfd0dd',width=2)
        for i in range(5):
            x=90+i*157.5;y=35+i*122.5
            draw.line((x,35,x,525),fill='#e5edf2');draw.line((90,y,720,y),fill='#e5edf2')
            draw.text((x,535),f'{west+(east-west)*i/4:.3f}°',font=ImageFont.truetype(font_path,20),fill='#486379',anchor='mt')
            draw.text((80,y),f'{north-(north-south)*i/4:.3f}°',font=ImageFont.truetype(font_path,20),fill='#486379',anchor='rm')
        for i,p in enumerate(points):
            x=90+(p['longitude']-west)/(east-west)*630;y=525-(p['latitude']-south)/(north-south)*490
            color=['#347d9f','#ad6b35','#7667a5','#28765d'][i%4];draw.ellipse((x-12,y-12,x+12,y+12),fill=color)
            draw.ellipse((750,48+i*38,766,64+i*38),fill=color);draw.text((780,45+i*38),str(i+1)+'. '+p['name'][:22],font=ImageFont.truetype(font_path,21),fill='#173957')
        draw.text((750,540),'공식 저장 좌표 · 경유 경로 아님',font=ImageFont.truetype(font_path,21),fill='#486379')
        out=io.BytesIO();image.save(out,format='PNG');return out.getvalue()
    if chart.get('kind')=='flow':
        total=sum(values);y=0;gap=55;span=490-gap*(len(values)-1);source_top=(600-span)/2
        for i,(label,value)in enumerate(zip(labels,values)):
            thickness=value/total*span if total else 0;target=50+y+i*gap+thickness/2;mid=source_top+y+thickness/2
            color=['#7aa9c7','#7cbbaf','#8ca5ce','#c0ab82','#a49bbc','#7babae','#b3c4cd'][i%7]
            points=[]
            for j in range(41):
                t=j/40;x=65+710*t;ease=3*t*t-2*t*t*t;cy=mid+(target-mid)*ease;points.append((x,cy-thickness/2))
            for j in range(40,-1,-1):
                t=j/40;x=65+710*t;ease=3*t*t-2*t*t*t;cy=mid+(target-mid)*ease;points.append((x,cy+thickness/2))
            draw.polygon(points,fill=color);draw.text((800,target-22),str(label)[:26],font=font,fill='#294c67');draw.text((800,target+8),f'${value:,.0f}',font=ImageFont.truetype(font_path,22),fill='#5e778d');y+=thickness
        draw.rectangle((45,source_top,65,source_top+span),fill='#285e92');draw.text((35,source_top-40),'미국',font=font,fill='#294c67');out=io.BytesIO();image.save(out,format='PNG');return out.getvalue()
    if chart.get('kind')=='network':
        ids=chart['node_ids'];positions={key:(220+(index%3)*375,110+(index//3)*120)for index,key in enumerate(ids)}
        image=Image.new('RGB',(1200,max(360,((len(ids)+2)//3)*120+80)),'white');draw=ImageDraw.Draw(image)
        for edge in chart['edges']:
            a,b=positions[edge['from']],positions[edge['to']];draw.line([a,b],fill='#8da8c6',width=4)
            import math
            angle=math.atan2(b[1]-a[1],b[0]-a[0]);radius=min(155/max(abs(math.cos(angle)),.000001),45/max(abs(math.sin(angle)),.000001));tip=(b[0]-radius*math.cos(angle),b[1]-radius*math.sin(angle))
            draw.polygon([tip,(tip[0]-15*math.cos(angle-.5),tip[1]-15*math.sin(angle-.5)),(tip[0]-15*math.cos(angle+.5),tip[1]-15*math.sin(angle+.5))],fill='#43749e')
        for key,label in zip(ids,labels):
            x,y=positions[key];draw.rounded_rectangle((x-145,y-35,x+145,y+35),radius=12,fill='#edf4fb',outline='#7b9dbd',width=2);draw.text((x,y),str(label)[:17],font=font,fill='#173957',anchor='mm')
        out=io.BytesIO();image.save(out,format='PNG');return out.getvalue()
    maximum=max([v for v in values if v is not None]+[1])
    for index,(label,value)in enumerate(zip(labels,values)):
        y=60+index*130;draw.text((20,y+15),str(label),font=font,fill='#17253b')
        if value is not None:
            width=max(1,int(max(0,value)/maximum*620));draw.rectangle((310,y,310+width,y+65),fill=['#1649a8','#7842a2','#27634d'][index%3])
        draw.text((955,y+15),'미확인'if value is None else f'{value:,}',font=font,fill='#17253b')
    out=io.BytesIO();image.save(out,format='PNG');return out.getvalue()


def lines(doc):
    yield 'title', doc['title']
    yield 'body', '보고서 작성 '+doc['as_of']+' · 버전 '+str(doc['version'])
    for section in doc['sections']:
        yield 'heading', section['heading']
        for paragraph in section['text'].splitlines():
            yield 'body', paragraph
    for table in doc.get('tables',[]):
        if table.get('rows'):
            yield 'heading',table['heading']
            yield 'table',table
    for chart in doc.get('charts',[]):
        if chart.get('hidden'):continue
        yield 'heading',chart['heading']
        yield 'chart',chart
    yield 'heading', '출처'
    for ref in doc['citations']:
        yield 'body', ref['title']+' · '+ref['url']
    yield 'heading', '해석과 한계'
    for item in doc['limitations']:
        yield 'body', item
    if doc.get('include_provenance_hash'):yield 'body', '자료 스냅샷 SHA-256 '+doc['dataset_snapshot_sha256']


def export_html(doc):
    content=[]
    for style,text in lines(doc):
        if style=='chart':
            content.append('<img style="width:100%;height:auto" alt="'+html.escape(text['heading'])+' (수치는 위 표 참조)" src="data:image/png;base64,'+base64.b64encode(chart_png(text)).decode()+'">')
            continue
        if style=='table':
            content.append('<table><thead><tr>'+''.join('<th>'+html.escape(str(v))+'</th>' for v in text['columns'])+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in row)+'</tr>' for row in text['rows'])+'</tbody></table>')
            continue
        tag={'title':'h1','heading':'h2','body':'p'}[style]
        content.append('<'+tag+'>'+html.escape(text)+'</'+tag+'>')
    return ('<!doctype html><html lang="ko"><meta charset="utf-8"><title>'+html.escape(doc['title'])+
            '</title><style>body{font:15px/1.8 "Malgun Gothic",sans-serif;max-width:900px;margin:40px auto;padding:0 24px;color:#17253b}h1{font-size:28px}h2{font-size:20px;margin-top:28px}p{white-space:pre-wrap;overflow-wrap:anywhere}table{width:100%;border-collapse:collapse}th,td{border:1px solid #ccd5e0;padding:8px;text-align:left;overflow-wrap:anywhere}th{background:#eef3f8}thead{display:table-header-group}@page{size:A4;margin:22mm}h1,h2{break-after:avoid}p{orphans:3;widows:3}</style>'+
            ''.join(content)+'</html>').encode('utf-8')


def export_docx(doc):
    paragraphs=[];images=[]
    for style,text in lines(doc):
        if style=='body' and not text.strip():continue
        if style=='chart':
            images.append(chart_png(text));index=len(images)
            import struct
            image_width,image_height=struct.unpack('>II',images[-1][16:24]);extent_height=str(round(5975350*image_height/image_width))
            paragraphs.append('<w:p><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"><wp:extent cx="5975350" cy="'+extent_height+'"/><wp:docPr id="'+str(index)+'" name="Chart"/><a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="0" name="chart.png"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:embed="chart'+str(index)+'"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="5975350" cy="'+extent_height+'"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>')
            continue
        if style=='table':
            rows=[]
            for index,row in enumerate([text['columns'],*text['rows']]):
                cells=''.join('<w:tc><w:tcPr><w:tcW w:w="3000" w:type="dxa"/></w:tcPr><w:p><w:r><w:t xml:space="preserve">'+escape(str(v))+'</w:t></w:r></w:p></w:tc>' for v in row)
                rows.append('<w:tr><w:trPr><w:cantSplit/>'+('<w:tblHeader/>' if index==0 else '')+'</w:trPr>'+cells+'</w:tr>')
            paragraphs.append('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>'+''.join('<w:'+n+' w:val="single" w:sz="4" w:color="CBD5E1"/>' for n in ('top','left','bottom','right','insideH','insideV'))+'</w:tblBorders></w:tblPr>'+''.join(rows)+'</w:tbl><w:p/>')
            continue
        name={'title':'Title','heading':'Heading1','body':'Normal'}[style]
        keep='<w:keepLines/>'if 'https://'in text and len(text)<1500 else''
        if text in doc.get('limitations',[])[:-1]:keep+='<w:keepNext/>'
        paragraphs.append('<w:p><w:pPr><w:pStyle w:val="'+name+'"/>'+keep+'</w:pPr><w:r><w:t xml:space="preserve">'+escape(text)+'</w:t></w:r></w:p>')
    namespace='xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    styles='''<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
      <w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Malgun Gothic" w:eastAsia="맑은 고딕"/><w:sz w:val="22"/><w:color w:val="17253B"/></w:rPr></w:rPrDefault></w:docDefaults>
      <w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:pPr><w:spacing w:after="160" w:line="300" w:lineRule="auto"/></w:pPr></w:style>
      <w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/></w:pPr><w:rPr><w:b/><w:color w:val="000000"/><w:sz w:val="40"/></w:rPr></w:style>
      <w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="260" w:after="160"/></w:pPr><w:rPr><w:b/><w:color w:val="000000"/><w:sz w:val="28"/></w:rPr></w:style></w:styles>'''
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as package:
        package.writestr('[Content_Types].xml','''<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>''')
        package.writestr('_rels/.rels','''<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>''')
        for index,data in enumerate(images,1):package.writestr('word/media/chart'+str(index)+'.png',data)
        package.writestr('word/_rels/document.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="styles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'+''.join('<Relationship Id="chart'+str(i)+'" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/chart'+str(i)+'.png"/>'for i in range(1,len(images)+1))+'</Relationships>')
        package.writestr('word/styles.xml',styles)
        package.writestr('word/document.xml','<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document '+namespace+'><w:body>'+''.join(paragraphs)+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1247" w:right="1247" w:bottom="1247" w:left="1247"/></w:sectPr></w:body></w:document>')
    return buffer.getvalue()


def export_pdf(doc):
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,KeepTogether
        from reportlab.lib import colors
    except ImportError as exc:
        raise ValueError('PDF 출력 의존성이 없습니다. requirements-export.txt를 설치하세요.') from exc
    candidates=[os.environ.get('KOTRA_REPORT_FONT',''),'C:/Windows/Fonts/malgun.ttf','/usr/share/fonts/truetype/nanum/NanumGothic.ttf']
    font=next((p for p in candidates if p and Path(p).is_file()),None)
    if not font:
        raise ValueError('한글 TrueType 폰트 경로를 KOTRA_REPORT_FONT로 설정하세요.')
    if 'KotraKorean' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('KotraKorean',font))
    styles={k:ParagraphStyle(k,fontName='KotraKorean',fontSize=size,leading=leading,spaceAfter=after,wordWrap='CJK',alignment=TA_LEFT,keepWithNext=k!='body')
            for k,size,leading,after in [('title',21,30,18),('heading',14,22,10),('body',10.5,18,8)]}
    content=[];limitations_start=None
    for style,text in lines(doc):
        if style=='heading'and text=='해석과 한계':limitations_start=len(content)
        if style=='chart':
            import struct
            png=chart_png(text);image_width,image_height=struct.unpack('>II',png[16:24])
            content.extend([Image(io.BytesIO(png),width=166*mm,height=166*mm*image_height/image_width),Spacer(1,12)]);continue
        if style=='table':
            rows=[[Paragraph(html.escape(str(v)),styles['body']) for v in row] for row in [text['columns'],*text['rows']]]
            table=Table(rows,colWidths=[166*mm/len(text['columns'])]*len(text['columns']),repeatRows=1,hAlign='LEFT')
            table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#eef3f8')),('GRID',(0,0),(-1,-1),.4,colors.HexColor('#cbd5e1')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7)]))
            content.extend([table,Spacer(1,12)]);continue
        if not text:content.append(Spacer(1,5));continue
        # Bound a paragraph so unusually long source URLs or notes can flow over pages.
        for start in range(0,len(text),2000):content.append(Paragraph(html.escape(text[start:start+2000]),styles[style]))
    if limitations_start is not None:content[limitations_start:]=[KeepTogether(content[limitations_start:])]
    out=io.BytesIO()
    def footer(canvas, document):
        canvas.setFont('KotraKorean',9);canvas.drawRightString(188*mm,13*mm,str(document.page))
    SimpleDocTemplate(out,pagesize=(210*mm,297*mm),rightMargin=22*mm,leftMargin=22*mm,topMargin=20*mm,bottomMargin=22*mm,
                      title=doc['title'],author='KOTRA local research workspace').build(content,onFirstPage=footer,onLaterPages=footer)
    return out.getvalue()


def export(doc, format):
    if format=='html':return export_html(doc),'text/html; charset=utf-8'
    if format=='docx':return export_docx(doc),'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    if format=='pdf':return export_pdf(doc),'application/pdf'
    raise ValueError('지원 형식은 html/pdf/docx입니다.')
