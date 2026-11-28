import os, json, requests

def pedir(endpoint, body):
    if os.getenv('OPENAI_RESPALDO','0') != '1':
        raise RuntimeError('Respaldo OpenAI desactivado')
    key=os.getenv('OPENAI_API_KEY','')
    if not key: raise RuntimeError('Falta OPENAI_API_KEY')
    res=requests.post('https://api.openai.com/v1/'+endpoint, headers={'Authorization':'Bearer '+key},json=body,timeout=120)
    if not res.ok: raise RuntimeError(f'OpenAI HTTP {res.status_code}')
    return res

def texto_json(partes):
    content=[]
    for p in partes:
        if 'text' in p: content.append({'type':'text','text':p['text']})
        elif 'inlineData' in p:
            d=p['inlineData']; content.append({'type':'image_url','image_url':{'url':'data:'+d['mimeType']+';base64,'+d['data']}})
    res=pedir('chat/completions',{'model':os.getenv('OPENAI_TEXT_MODEL','gpt-4.1-mini'),'messages':[{'role':'user','content':content}],'response_format':{'type':'json_object'},'max_completion_tokens':3000})
    return json.loads(res.json()['choices'][0]['message']['content'])

def speech(texto,destino,indice,emocion):
    voice=('ash','coral','onyx','shimmer')[indice%4]
    res=pedir('audio/speech',{'model':os.getenv('OPENAI_TTS_MODEL','gpt-4o-mini-tts'),'voice':voice,'input':texto,'instructions':'Español dominicano conversacional, emoción '+emocion+'. Lee solo el texto.','response_format':'wav'})
    if not res.content.startswith(b'RIFF'): raise RuntimeError('OpenAI no devolvió WAV')
    destino.write_bytes(res.content)
