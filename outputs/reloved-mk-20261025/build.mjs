import fs from 'node:fs/promises';
import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';
const out = decodeURIComponent(new URL('.', import.meta.url).pathname);
const contacts = JSON.parse(await fs.readFile(out+'contacts.json','utf8'));
const subject = 'Local reuse in Milton Keynes: introducing ReLoved';
const paragraphs = [
 'Hello Community Action: MK team,',
 'I’m Guillermo from GreenHill Edge, the team behind ReLoved, a free app that helps people give away items they no longer need and find useful things nearby.',
 'We’d like to introduce ReLoved to community groups across Milton Keynes and explore whether it could support local reuse and help residents pass useful items on to others.',
 'Your work connecting local organisations makes Community Action: MK a helpful place to start. Could you point us towards community development coordinators, residents’ groups or charities that might be interested? We’d also welcome a short conversation about whether a small introduction through your networks would be appropriate.',
 'Would someone from your team be available for a 15-minute call in the next couple of weeks? I can share a short overview and demonstrate how the app works.',
 'ReLoved on the App Store: https://apps.apple.com/gb/app/reloved-give-find/id6759441963',
 'If another colleague handles community partnerships, I’d appreciate being pointed in the right direction.',
 'Kind regards,\nGuillermo Almonacid\nGreenHill Edge | ReLoved\nteam@greenhilledge.co.uk'
];
const body=paragraphs.join('\n\n');
await fs.writeFile(out+'ReLoved_Email_Draft.txt',`From: team@greenhilledge.co.uk\nTo: support@communityactionmk.org\nSubject: ${subject}\n\n${body}\n`);
await fs.writeFile(out+'ReLoved_Email_Draft.eml',`From: Guillermo Almonacid <team@greenhilledge.co.uk>\r\nTo: support@communityactionmk.org\r\nSubject: ${subject}\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=UTF-8\r\nX-Unsent: 1\r\n\r\n${body.replaceAll('\n','\r\n')}\r\n`);
const wb=Workbook.create();
const sh=wb.worksheets.add('Contactos');
sh.showGridLines=false; sh.tabColor='#496B50';
sh.getRange('A2').values=[['ReLoved: contactos en Milton Keynes']];
sh.getRange('A2').format.font={name:'Arial',size:16,bold:true,color:'#2E4932'};
sh.getRange('A3').values=[['Consultado: 25/10/2026. Afinidad estimada; interés no confirmado.']];
sh.getRange('A3').format.font={name:'Arial',size:11,italic:true,color:'#59655C'};
sh.getRange('A4').values=[['48 consejos locales y 15 contactos adicionales. Filtrar por prioridad y tipo.']];
const headers=['Prioridad','Organización','Área / localidad','Persona / equipo','Email público','Teléfono público','Encaje propuesto','Primer acercamiento','Estado','Consultado','Fuente pública','Notas y límites','ID','Tipo'];
sh.getRange('A6:N6').values=[headers];
const serial=(Date.UTC(2026,9,25)-Date.UTC(1899,11,30))/86400000;
const rows=contacts.map(c=>[c.priority,c.org,c.area,c.person,c.email,c.phone,c.fit,c.action,c.status,serial,c.url,c.notes,c.id,c.category]);
sh.getRange(`A7:N${6+rows.length}`).values=rows;
const used=sh.getRange(`A6:N${6+rows.length}`);
used.format.font={name:'Arial',size:11,color:'#27362D'};
used.format.verticalAlignment='center'; used.format.wrapText=true;
used.format.rowHeight=62;
const table=sh.tables.add(`A6:N${6+rows.length}`,true,'ContactosMK');
table.style='TableStyleMedium4'; table.showFilterButton=true;
sh.getRange('A6:N6').format={fill:'#496B50',font:{name:'Arial',size:11,bold:true,color:'#FFFFFF'},horizontalAlignment:'center',verticalAlignment:'center',wrapText:true,rowHeight:32};
const widths=[13,47,28,41,47,21,54,64,20,15,70,78,9,25];
const letters='ABCDEFGHIJKLMN'; widths.forEach((w,i)=>sh.getRange(`${letters[i]}6:${letters[i]}${6+rows.length}`).format.columnWidth=w);
sh.getRange(`J7:J${6+rows.length}`).setNumberFormat('dd/mm/yyyy');
sh.getRange(`E7:F${6+rows.length}`).setNumberFormat('@');
sh.getRange(`E7:E${6+rows.length}`).format.font.color='#305E79';
sh.getRange(`K7:K${6+rows.length}`).format.font.color='#305E79';
sh.getRange(`I7:I${6+rows.length}`).dataValidation={rule:{type:'list',values:['Sin contactar','Borrador preparado','Contactado','Respondió','Sin interés','Revisar contacto']}};
const caIndex=contacts.findIndex(c=>c.org==='Community Action: MK');
sh.getRange(`I${7+caIndex}`).values=[['Borrador preparado']];
sh.freezePanes.freezeRows(6); sh.freezePanes.freezeColumns(2);
sh.getRange(`A7:A${6+rows.length}`).conditionalFormats.add('containsText',{text:'Alta',format:{fill:'#E3EDDE',font:{bold:true,color:'#31563B'}}});
const mail=wb.worksheets.add('Correo y uso'); mail.showGridLines=false;
mail.getRange('A2').values=[['Correo inicial y uso de la lista']];mail.getRange('A2').format.font={name:'Arial',size:16,bold:true,color:'#2E4932'};
const notes=[
 ['Remitente','team@greenhilledge.co.uk'],
 ['Destinatario','support@communityactionmk.org'],
 ['Asunto',subject],
 ...paragraphs.map((p,i)=>[i===0?'Borrador en inglés':'',p]),
 ['Primeros contactos','Empezar por Community Action: MK, Waste Education, Reuse MK, MKCAN, The Old Bath House y Woughton. Prioridad editorial por encaje y capacidad de conexión.'],
 ['Council / Eco Champions','Sustituir el párrafo sobre Community Action por: Could ReLoved be relevant to your waste reduction work or the parish Eco Champions network? We’d welcome a short introduction and advice on the right local contacts.'],
 ['Consejo local','Sustituir el párrafo sobre Community Action por: Could you put us in touch with your community development coordinator, Eco Champion or residents’ group contacts? We’d like to explore sharing a short introduction through a local newsletter or community event.'],
 ['Charity / reutilización','Sustituir el párrafo sobre Community Action por: We’d like to understand whether ReLoved could complement your existing donation and community support work. Could we arrange a short conversation about suitable items, local awareness and your existing processes?'],
 ['Cobertura por barrios','El listado incluye los 48 consejos del directorio municipal consultado. Sus clerks son vías de entrada a barrios y pueblos. No se ha identificado un coordinador independiente para cada estate o barrio. Pedir al clerk el responsable vigente, asociaciones de residentes y centros comunitarios.'],
 ['Verificación','Direcciones publicadas en fuentes públicas consultadas el 25/10/2026. No se ha verificado la entrega del correo ni contactado a las personas. Nombres de clerks proceden del directorio municipal y pueden cambiar.'],
 ['Criterio de prioridad','Alta: relación directa con reutilización, acceso a redes o primer piloto urbano. Media: difusión y alianzas que requieren explorar el encaje. Ampliación: extender alcance a pueblos y áreas menores. Prioridad e interés potencial son valoraciones, no hechos confirmados.'],
 ['ReLoved','App gratuita de GreenHill Edge Ltd para regalar y encontrar objetos cerca. Fuente del producto: https://apps.apple.com/gb/app/reloved-give-find/id6759441963'],
 ['Seguimiento','Registrar respuesta y responsable confirmado en Estado / Notas. Personalizar y enviar por separado. El borrador no compromete acuerdos, recogidas, subvenciones o servicios.']
];
mail.getRange(`A4:B${3+notes.length}`).values=notes;
mail.getRange(`A4:B${3+notes.length}`).format={font:{name:'Arial',size:11,color:'#27362D'},wrapText:true,verticalAlignment:'center',rowHeight:64};
mail.getRange(`A4:A${3+notes.length}`).format={fill:'#EEF2E9',font:{name:'Arial',size:11,bold:true,color:'#31563B'},wrapText:true,columnWidth:25};
mail.getRange(`B4:B${3+notes.length}`).format.columnWidth=128;
for(let i=0;i<notes.length;i++)if(notes[i][1].length>320)mail.getRange(`A${4+i}:B${4+i}`).format.rowHeight=90;
wb.recalculate();
console.log((await wb.inspect({kind:'table',range:'Contactos!A6:F11',tableMaxRows:6,tableMaxCols:6,maxChars:3500})).ndjson);
console.log((await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!',options:{useRegex:true,maxResults:20},maxChars:1000})).ndjson);
for(const [name,range,file] of [['Contactos','A1:F11','contacts-preview.png'],['Correo y uso','A1:B10','email-preview.png']]){
 const img=await wb.render({sheetName:name,range,scale:1,format:'png'}); await fs.writeFile(out+file,new Uint8Array(await img.arrayBuffer()));
}
const xlsx=await SpreadsheetFile.exportXlsx(wb);await xlsx.save(out+'ReLoved_Milton_Keynes_Contacts_2026-10-25.xlsx');
console.log(JSON.stringify({rows:contacts.length,emails:contacts.filter(c=>c.email).length,parishes:contacts.filter(c=>c.category==='Consejo local').length,output:out}));
