from pathlib import Path
p=Path('../APP_FICHA_DARPE/src/pdf.js');s=p.read_text(encoding='utf-8')
s=s.replace('concatTransformationMatrix}', 'concatTransformationMatrix,beginText,endText,setFillingColor,setFontAndSize,setCharacterSpacing,moveText,showText}')
a='if(measured>field.width){p.pushOperators(pushGraphicsState(),concatTransformationMatrix'
b="if(measured>field.width&&text.length>1&&(field.width-measured)/(text.length-1)>=-size*.1){p.pushOperators(pushGraphicsState(),beginText(),setFillingColor(rgb(0,0,0)),setFontAndSize(p.node.newFontDictionary(font.name,font.ref),size),setCharacterSpacing((field.width-measured)/(text.length-1)),moveText(field.x,h-field.baseline),showText(font.encodeText(text)),endText(),popGraphicsState());}else if(measured>field.width){p.pushOperators(pushGraphicsState(),concatTransformationMatrix"
assert a in s;s=s.replace(a,b)
Path('tmp/darpe-modelo/pdf-spacing.js').write_text(s,encoding='utf-8')
