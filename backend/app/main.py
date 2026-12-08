from datetime import date, datetime, timedelta
import os
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from passlib.context import CryptContext
from sqlalchemy import func, inspect, text
from sqlalchemy.orm import Session
from .database import Base, engine, get_db
from .models import *

app=FastAPI(title='AssentaMais — Produção e Estoque',version='1.0.0')
app.add_middleware(CORSMiddleware,allow_origins=['*'],allow_methods=['*'],allow_headers=['*'])
pwd=CryptContext(schemes=['bcrypt'],deprecated='auto'); oauth=OAuth2PasswordBearer(tokenUrl='/api/auth/login',auto_error=False)
SECRET=os.getenv('SECRET_KEY','troque-esta-chave-no-arquivo-env')
PRODUCTS=[('AC I','AC-I',20),('Porcelanato INTERNO CINZA','PORC-INT',20),('PLUS Piso/Piso CZ','PLUS',20),('AC II','AC-II',20),('ACIII CINZA','AC-III-CZ',20),('ACIII M&G BRANCO','AC-III-BR',20),('ACIII MAX Grandes Formatos','AC-III-MAX',20),('Massa Projetada MULTIUSO','MP-MULTI',20),('Cimento estrutural Branco TOLTECA CEMEX','CIM-EST-BR',25),('Argamassa Refratária','REFR',5),('GESSO','GESSO',40),('Gesso Rápido','GESSO-R',1),('Cal CH3','CAL-CH3',None),('Cal PINTURA','CAL-PINT',None),('C.Colante AC I','COL-AC-I',5),('Cimento comum CP II','CIM-CP-II',5),('Cimentinho Branco','CIM-BR',1)]
LEGACY_PRODUCT_NAMES={'AC I','Porcelanato INTERNO CINZA','PLUS Piso/Piso CZ','AC II','ACIII CINZA','ACIII M&G BRANCO','ACIII MAX Grandes Formatos','Massa Projetada MULTIUSO','Cimento estrutural Branco TOLTECA CEMEX','Argamassa Refratária','GESSO','Gesso Rápido','Cal CH3','Cal PINTURA','C.Colante AC I','Cimento comum CP II','Cimentinho Branco'}
for tipo,cores,weight in [('FLEXIVEL',['BEGE','BRANCO','CARAMELO','CERAMICA','CINZA ESCURO','CREME','GELO','GRAFITE','MARROM','CINZA PLATINA','PRETO','CAFE'],1),('PORCELATEX 1KG',['BEGE','BRANCO','CARAMELO','CINZA PLATINA','CREME','MARFIM','MARROM','MARROM CAFE','PRETO'],1),('PORCELATEX 5KG',['BEGE','BRANCO','CARAMELO','CINZA PLATINA','CREME','MARFIM','MARROM','PRETO'],5),('PISCINA 5KG',['AZUL PISCINA','BRANCO PISCINA'],5)]:
 for cor in cores: PRODUCTS.append((f'REJUNTE {tipo} ASSENTAMAIS {cor}',f'REJ-{tipo.replace(" ","")}-{cor.replace(" ","")}',weight))

def current_user(raw:str|None=Depends(oauth),db:Session=Depends(get_db)):
 if not raw:return None
 try:
  u=db.get(User,int(jwt.decode(raw,SECRET,algorithms=['HS256'])['sub']));return u if u and u.active else None
 except (JWTError,ValueError,KeyError):return None
def auth(u=Depends(current_user)):
 if not u:raise HTTPException(401,'Faça login para continuar')
 return u
def manager(u=Depends(auth)):
 if u.role not in ('admin','gestao','gerente'):raise HTTPException(403,'Acesso restrito à gestão')
 return u
def log(db,entity,eid,action,user,reason=None):db.add(AuditLog(entity=entity,entity_id=eid,action=action,username=user.username if user else 'sistema',reason=reason))
def item_dict(x):
 d={c.name:getattr(x,c.name) for c in x.__table__.columns}
 for k,v in d.items():
  if isinstance(v,datetime):d[k]=v.isoformat()
 return d

@app.on_event('startup')
def startup():
 Base.metadata.create_all(bind=engine)
 # Additive migrations repair older installations without discarding their stock/history.
 additions={'products':{'code':'VARCHAR(60)','package_weight':'DOUBLE PRECISION','stock':'INTEGER DEFAULT 0','minimum_stock':'INTEGER DEFAULT 0','unit':"VARCHAR(20) DEFAULT 'sacos'",'active':'BOOLEAN DEFAULT TRUE'},'raw_materials':{'code':'VARCHAR(60)','brand':'VARCHAR(120)','category':"VARCHAR(60) DEFAULT 'insumo'",'current_stock':'DOUBLE PRECISION DEFAULT 0','minimum_stock':'DOUBLE PRECISION DEFAULT 0'},'productions':{'observation':'TEXT','operator':'VARCHAR(120)','shift':'VARCHAR(40)','brand_lot':'VARCHAR(120)','sand_kg':'DOUBLE PRECISION DEFAULT 0','cement_kg':'DOUBLE PRECISION DEFAULT 0','additive_kg':'DOUBLE PRECISION DEFAULT 0','loss_kg':'DOUBLE PRECISION DEFAULT 0','safety_margin_kg':'DOUBLE PRECISION DEFAULT 0','actual_weight_kg':'DOUBLE PRECISION','additive_r_kg':'DOUBLE PRECISION DEFAULT 0','additive_c_kg':'DOUBLE PRECISION DEFAULT 0','cement_brand':'VARCHAR(120)','production_hour':'VARCHAR(20)','raw_lot':'VARCHAR(120)','cellulose_kg':'DOUBLE PRECISION DEFAULT 0','resin_kg':'DOUBLE PRECISION DEFAULT 0','hydrated_lime_kg':'DOUBLE PRECISION DEFAULT 0','filler_kg':'DOUBLE PRECISION DEFAULT 0','pigment_kg':'DOUBLE PRECISION DEFAULT 0','created_by':'VARCHAR(80)','canceled_reason':'TEXT'},'dispatches':{'stock_deducted':'BOOLEAN DEFAULT FALSE'}}
 dispatch_stock_column_added=False
 with engine.begin() as c:
  for t,cols in additions.items():
   existing={v['name'] for v in inspect(c).get_columns(t)}
   for col,definition in cols.items():
    if col not in existing:
     c.execute(text(f'ALTER TABLE {t} ADD COLUMN {col} {definition}'))
     if t=='dispatches' and col=='stock_deducted':dispatch_stock_column_added=True
 db=next(get_db())
 try:
  if dispatch_stock_column_added:
   for dispatch_row in db.query(Dispatch).filter(Dispatch.status.in_(['solicitada','separada'])).all():
    for dispatch_item in db.query(DispatchItem).filter_by(dispatch_id=dispatch_row.id).all():
     product=db.get(Product,dispatch_item.product_id)
     if product:product.stock+=dispatch_item.quantity
    dispatch_row.stock_deducted=False
   db.query(Dispatch).filter(Dispatch.status.in_(['carregada','finalizada'])).update({'stock_deducted':True},synchronize_session=False)
  db.execute(text("UPDATE users SET role='gestao' WHERE role='gerente'"))
  if not db.query(User).count():db.add_all([User(username='admin',password_hash=pwd.hash('123456'),role='admin'),User(username='gestao',password_hash=pwd.hash('123456'),role='gestao'),User(username='producao',password_hash=pwd.hash('123456'),role='producao')])
  # Sincronização idempotente: não usar add_all em lote aqui, porque versões
  # antigas podem ter o mesmo código com outro nome (ex.: PLUS).
  def upsert_product(name, code, weight=20):
   product=db.query(Product).filter(Product.code==code).first()
   named=db.query(Product).filter(func.lower(Product.name)==name.lower()).first()
   if not product:product=named
   elif named and named.id!=product.id:
    # Preserva fórmulas/histórico da linha antiga e deixa apenas um cadastro
    # ativo para o código oficial.
    db.query(RecipeItem).filter(RecipeItem.product_id==named.id).update({'product_id':product.id},synchronize_session=False)
    named.active=False
   if product:
    product.name=name; product.code=code; product.package_weight=weight; product.active=True
    return product
   product=Product(name=name,code=code,package_weight=weight,active=True)
   db.add(product); db.flush()
   return product
  for n,c,w in PRODUCTS:
   upsert_product(n,c,w)
  for n,c,w in [('Chapisco','CHAPISCO',20),('PEDRA NT. CINZA','PEDRAS-CZ',20),('BRANCA/BEGE/COLORIDA','PEDRAS-COLOR',20),('PEDRA NAT. BRANCA','PEDRAS-BR',20),('REBOCO INTERNO','REBOCO-INT',20),('ARGAMASSA C1','ARG-C1',20),('ARGAMASSA C2','ARG-C2',20)]:
   upsert_product(n,c,w)
  official_names=['AC1','AC2 / P. INTERNO','AC3','PLUS','MASSA PRONTA','CHAPISCO','AC3 BRANCA','PEDRA NT. CINZA','BRANCA/BEGE/COLORIDA','PEDRA NAT. BRANCA','REBOCO INTERNO','ARGAMASSA C1','ARGAMASSA C2']
  official_names += [name for name,code,weight in PRODUCTS]
  for product in db.query(Product).all():
   if product.name not in official_names:product.active=False
  official_specs=[('AC1','AC1',20),('AC2 / P. INTERNO','AC2-P-INTERNO',20),('AC3','AC3',20),('PLUS','PLUS',20),('MASSA PRONTA','MASSA-PRONTA',20),('CHAPISCO','CHAPISCO',20),('AC3 BRANCA','AC3-BRANCA',20),('PEDRA NT. CINZA','PEDRA-NT-CINZA',20),('BRANCA/BEGE/COLORIDA','BRANCA-BEGE-COLORIDA',20),('PEDRA NAT. BRANCA','PEDRA-NAT-BRANCA',20),('REBOCO INTERNO','REBOCO-INTERNO',20),('ARGAMASSA C1','ARGAMASSA-C1',20),('ARGAMASSA C2','ARGAMASSA-C2',20)]
  for n,c,w in official_specs:
   product=db.query(Product).filter((func.lower(Product.name)==n.lower())|(Product.code==c)).first()
   upsert_product(n,c,w)
  # Nomes usados nas primeiras versões do protótipo. Depois que os oficiais
  # existem, transfere fórmulas/estoque e oculta os nomes antigos.
  legacy_aliases={'AC I':'AC1','Porcelanato INTERNO CINZA':'AC2 / P. INTERNO','PLUS Piso/Piso CZ':'PLUS','AC II':'AC2 / P. INTERNO','ACIII CINZA':'AC3','ACIII M&G BRANCO':'AC3 BRANCA','Massa Projetada MULTIUSO':'MASSA PRONTA'}
  for old_name,new_name in legacy_aliases.items():
   old=db.query(Product).filter(func.lower(Product.name)==old_name.lower(),Product.active.is_(True)).first()
   new=db.query(Product).filter(func.lower(Product.name)==new_name.lower()).first()
   if old and new and old.id!=new.id:
    db.query(RecipeItem).filter(RecipeItem.product_id==old.id).update({'product_id':new.id},synchronize_session=False)
    old.active=False
  # Retira da operação os demais cadastros do protótipo antigo. Eles não são
  # produtos oficiais e causavam duplicidade visual na seleção da produção.
  for product in db.query(Product).all():
   if product.name in LEGACY_PRODUCT_NAMES:product.active=False
  for n,c,w in PRODUCTS:
   upsert_product(n,c,w)
  db.flush()
  # Reaponta fórmulas antigas para os nomes oficiais, evitando IDs órfãos na tela.
  aliases={'PEDRAS NT. CINZA':'PEDRA NT. CINZA','PEDRAS NT. BRANCA':'PEDRA NAT. BRANCA','PEDRAS NAT. BRANCA':'PEDRA NAT. BRANCA','Reboco Interno':'REBOCO INTERNO','Argamassa C1':'ARGAMASSA C1','Argamassa C2':'ARGAMASSA C2'}
  for old_name,new_name in aliases.items():
   old=db.query(Product).filter(func.lower(Product.name)==old_name.lower()).first(); new=db.query(Product).filter(func.lower(Product.name)==new_name.lower()).first()
   if old and new and old.id!=new.id:
    db.query(RecipeItem).filter(RecipeItem.product_id==old.id).update({'product_id':new.id},synchronize_session=False)
    old.active=False
  # Evita que a mesma matéria-prima seja contabilizada duas vezes após uma migração.
  seen=set()
  for recipe in db.query(RecipeItem).order_by(RecipeItem.id).all():
   key=(recipe.product_id,recipe.material_id)
   if key in seen:db.delete(recipe)
   else:seen.add(key)
  if not db.query(RawMaterial).count():db.add_all([RawMaterial(name=n,unit='kg',category=c) for n,c in [('Areia','agregado'),('Cimento','ligante'),('Aditivo','aditivo'),('Resina','aditivo'),('Celulose','aditivo'),('Cal hidratado','ligante'),('Filler','carga')]])
  db.flush()
  # Carga opcional para validação local. Remover SEED_TEST_STOCK do compose antes da VPS.
  if os.getenv('SEED_TEST_STOCK','0')=='1':
   for material in db.query(RawMaterial).all():
    if material.current_stock is None or material.current_stock<=0:material.current_stock=5000
  # Fórmulas mínimas transcritas da ficha de controle da fábrica.
  if True:
   materials={m.name.lower():m for m in db.query(RawMaterial).all()}
   def mat(name):
    key=name.lower()
    if key not in materials:
     materials[key]=RawMaterial(name=name,unit='kg',category='insumo');db.add(materials[key]);db.flush()
    return materials[key]
   formulas={
    'AC1':[('Areia',1600),('Cimento',400),('Celulose',3.8)],
    'AC2 / P. INTERNO':[('Areia',1550),('Cimento',450),('Celulose',4.5),('Resina',16)],
    'AC3':[('Areia',1500),('Cimento',500),('Celulose',4.5),('Resina',18)],
    'PLUS':[('Areia',1425),('Cimento',575),('Celulose',6.7),('Resina',29.3)],
    'MASSA PRONTA':[('Areia',1595),('Cimento',325),('Cal hidratado',80),('Celulose',0.4)],
    'Chapisco':[('Areia',1450),('Cimento',400),('Cal hidratado',100),('Celulose',0.5)],
    'AC3 BRANCA':[('Areia',750),('Cimento Branco',600),('Celulose',5),('Resina',40),('Filler',700)],
    'PEDRA NT. CINZA':[('Areia',1300),('Cimento Cinza',700),('Celulose',5),('Resina',50)],
    'Branca/Bege/Colorida':[('Areia',750),('Cimento Branco',600),('Celulose',5),('Resina',50),('Pigmento',3)],
    'PEDRA NAT. BRANCA':[('Areia',700),('Cimento Branco',600),('Celulose',5),('Resina',50),('Filler',700)]}
   formulas.update({'REBOCO INTERNO':formulas['MASSA PRONTA'],'ARGAMASSA C1':formulas['AC1'],'ARGAMASSA C2':formulas['AC2 / P. INTERNO']})
   formulas.update({'REJUNTE PORCELATEX 1KG ASSENTAMAIS CINZA PLATINA': [('Cimento Cinza', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0)], 'REJUNTE PORCELATEX 1KG ASSENTAMAIS PRETO': [('Cimento Cinza', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0), ('Pigmento Preto Urubu', 20.0)], 'REJUNTE PORCELATEX 1KG ASSENTAMAIS MARROM CAFÉ': [('Cimento Cinza', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0), ('Pigmento Preto Urubu', 1.8), ('Pigmento Marrom 658', 12.0)], 'REJUNTE PORCELATEX 1KG ASSENTAMAIS MARROM': [('Cimento Cinza', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0), ('Pigmento Marrom 658', 9.0)], 'REJUNTE PORCELATEX 1KG ASSENTAMAIS BEGE': [('Cimento Branco', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0), ('Pigmento Marrom 658', 1.6), ('Pigmento Amarelo 918 Lo', 1.0)], 'REJUNTE PORCELATEX 1KG ASSENTAMAIS MARFIM': [('Cimento Branco', 150.0), ('Cimento Cinza', 100.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0)], 'REJUNTE PORCELATEX 1KG ASSENTAMAIS CARAMELO': [('Cimento Branco', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0), ('Pigmento Amarelo 918 Lo', 2.35), ('Pigmento Marrom 658', 1.0)], 'REJUNTE PORCELATEX 1KG ASSENTAMAIS CINZA ESCURO': [('Cimento Branco', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0), ('Pigmento Preto Urubu', 3.0)], 'REJUNTE PORCELATEX 1KG ASSENTAMAIS CREME': [('Cimento Branco', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0), ('Pigmento Amarelo 918 Lo', 0.76)], 'REJUNTE PORCELATEX 5KG ASSENTAMAIS CINZA PLATINA': [('Cimento Cinza', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0)], 'REJUNTE PORCELATEX 5KG ASSENTAMAIS PRETO': [('Cimento Cinza', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0), ('Pigmento Preto Urubu', 20.0)], 'REJUNTE PORCELATEX 5KG ASSENTAMAIS MARROM': [('Cimento Cinza', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0), ('Pigmento Marrom 658', 9.0)], 'REJUNTE PORCELATEX 5KG ASSENTAMAIS BEGE': [('Cimento Branco', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0), ('Pigmento Marrom 658', 1.6), ('Pigmento Amarelo 918 Lo', 1.0)], 'REJUNTE PORCELATEX 5KG ASSENTAMAIS MARFIM': [('Cimento Branco', 150.0), ('Cimento Cinza', 100.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0)], 'REJUNTE PORCELATEX 5KG ASSENTAMAIS CARAMELO': [('Cimento Branco', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0), ('Pigmento Amarelo 918 Lo', 2.35), ('Pigmento Marrom 658', 1.0)], 'REJUNTE PORCELATEX 5KG ASSENTAMAIS CREME': [('Cimento Branco', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0), ('Pigmento Amarelo 918 Lo', 0.76)], 'REJUNTE PORCELATEX 5KG ASSENTAMAIS BRANCO': [('Cimento Branco', 250.0), ('Filler Malha 100', 750.0), ('Celulose Gmc 1150', 1.0), ('Resina', 10.0), ('Estearato Calcio', 3.0), ('Kolaflux 540', 1.5), ('Formiato Calcio', 4.0)], 'REJUNTE PISCINA 5KG ASSENTAMAIS BRANCO PISCINA': [('Cimento Branco', 125.0), ('Filler Malha 100', 375.0), ('Celulose Gmc 1150', 0.5), ('Resina', 7.5), ('Estearato Calcio', 1.5), ('Kolaflux 540', 0.25), ('Formiato Calcio', 2.0)], 'REJUNTE PISCINA 5KG ASSENTAMAIS AZUL PISCINA': [('Cimento Branco', 125.0), ('Filler Malha 100', 375.0), ('Celulose Gmc 1150', 0.5), ('Resina', 7.5), ('Estearato Calcio', 1.5), ('Kolaflux 540', 0.25), ('Formiato Calcio', 2.0), ('Pigmento Azul Celeste', 4.0)], 'REJUNTE FLEXIVEL ASSENTAMAIS CINZA PLATINA': [('Cimento Cinza', 150.0), ('Filler Malha 100', 450.0), ('Celulose Gmc 1150', 1.0), ('Resina', 5.0), ('Estearato Calcio', 1.3)], 'REJUNTE FLEXIVEL ASSENTAMAIS PRETO': [('Cimento Cinza', 150.0), ('Filler Malha 100', 450.0), ('Celulose Gmc 1150', 1.0), ('Resina', 5.0), ('Estearato Calcio', 1.3), ('Pigmento Preto Urubu', 10.0)], 'REJUNTE FLEXIVEL ASSENTAMAIS MARROM CAFÉ': [('Cimento Cinza', 150.0), ('Filler Malha 100', 450.0), ('Celulose Gmc 1150', 1.0), ('Resina', 5.0), ('Estearato Calcio', 1.3), ('Pigmento Preto Urubu', 0.9), ('Pigmento Marrom 658', 6.0)], 'REJUNTE FLEXIVEL ASSENTAMAIS MARROM': [('Cimento Cinza', 150.0), ('Filler Malha 100', 450.0), ('Celulose Gmc 1150', 1.0), ('Resina', 5.0), ('Estearato Calcio', 1.3), ('Pigmento Marrom 658', 4.5)], 'REJUNTE FLEXIVEL ASSENTAMAIS BEGE': [('Cimento Branco', 150.0), ('Filler Malha 100', 450.0), ('Celulose Gmc 1150', 1.0), ('Resina', 5.0), ('Estearato Calcio', 1.3), ('Pigmento Marrom 658', 0.8), ('Pigmento Amarelo 918 Lo', 0.5)], 'REJUNTE FLEXIVEL ASSENTAMAIS CARAMELO': [('Cimento Branco', 150.0), ('Filler Malha 100', 450.0), ('Celulose Gmc 1150', 1.0), ('Resina', 5.0), ('Estearato Calcio', 1.3), ('Pigmento Amarelo 918 Lo', 1.175), ('Pigmento Marrom 658', 0.5)], 'REJUNTE FLEXIVEL ASSENTAMAIS CINZA ESCURO': [('Cimento Branco', 150.0), ('Filler Malha 100', 450.0), ('Celulose Gmc 1150', 1.0), ('Resina', 5.0), ('Estearato Calcio', 1.3), ('Pigmento Preto Urubu', 1.5)], 'REJUNTE FLEXIVEL ASSENTAMAIS CREME': [('Cimento Branco', 150.0), ('Filler Malha 100', 450.0), ('Celulose Gmc 1150', 1.0), ('Resina', 5.0), ('Estearato Calcio', 1.3), ('Pigmento Amarelo 918 Lo', 0.38)], 'REJUNTE FLEXIVEL ASSENTAMAIS BRANCO': [('Cimento Branco', 150.0), ('Filler Malha 100', 450.0), ('Celulose Gmc 1150', 1.0), ('Resina', 5.0), ('Estearato Calcio', 1.3)], 'REJUNTE FLEXIVEL ASSENTAMAIS CERAMICA': [('Cimento Branco', 150.0), ('Filler Malha 100', 450.0), ('Celulose Gmc 1150', 1.0), ('Resina', 5.0), ('Estearato Calcio', 1.3), ('Pigmento Marrom 601', 4.0), ('Pigmento Vermelho 732', 1.5)], 'REJUNTE FLEXIVEL ASSENTAMAIS GELO': [('Cimento Branco', 100.0), ('Cimento Cinza', 50.0), ('Filler Malha 100', 450.0), ('Celulose Gmc 1150', 1.0), ('Resina', 5.0), ('Estearato Calcio', 1.3)], 'REJUNTE FLEXIVEL ASSENTAMAIS GRAFITE': [('Cimento Cinza', 150.0), ('Filler Malha 100', 450.0), ('Celulose Gmc 1150', 1.0), ('Resina', 5.0), ('Estearato Calcio', 1.3), ('Pigmento Preto Urubu', 3.5)]})
   if os.getenv('RESET_FORMULAS','0')=='1':
    for pname in formulas:
     product=db.query(Product).filter(func.lower(Product.name)==pname.lower()).first()
     if product:db.query(RecipeItem).filter_by(product_id=product.id).delete(synchronize_session=False)
   # Fórmulas dos rejuntes importadas das fichas enviadas.
   for product in db.query(Product).filter(Product.name.ilike('REJUNTE%')).all():
    name=product.name
    if 'FLEXIVEL' in name:
     formulas.setdefault(name,[('Cimento Cinza' if not any(c in name for c in ['BEGE','BRANCO','CARAMELO','CINZA ESCURO','CREME','CERAMICA']) else 'Cimento Branco',150),('Filler Malha 100',450),('Celulose GMC 1150',1),('Resina',5),('Estearato Calcio',1.3)])
    elif 'PISCINA' in name:
     formulas.setdefault(name,[('Cimento Branco',125),('Filler Malha 100',375),('Celulose GMC 1150',0.5),('Resina',7.5),('Estearato Calcio',1.5),('Kolaflux 540',0.25),('Formiato Calcio',2)])
    else:
     formulas.setdefault(name,[('Cimento Cinza' if 'CINZA PLATINA' not in name and 'PRETO' not in name else 'Cimento Cinza',250),('Filler Malha 100',750),('Celulose GMC 1150',1),('Resina',10),('Estearato Calcio',3),('Kolaflux 540',1.5),('Formiato Calcio',4)])
   for pname,items in formulas.items():
    product=db.query(Product).filter(func.lower(Product.name)==pname.lower()).first()
    if product and not db.query(RecipeItem).filter_by(product_id=product.id).first():
     for mname,qty in items:db.add(RecipeItem(product_id=product.id,material_id=mat(mname).id,quantity_per_batch=qty,notes='Mínimo previsto na ficha de controle'))
   # Segunda sincronização: corrige instalações antigas em que o produto já
   # existia, mas a fórmula não foi vinculada ao ID oficial.
   db.flush()
   for pname,items in formulas.items():
    product=db.query(Product).filter(func.lower(Product.name)==pname.lower(),Product.active.is_(True)).first()
    if not product:continue
    existing_ids={r.material_id for r in db.query(RecipeItem).filter_by(product_id=product.id).all()}
    for mname,qty in items:
     material=mat(mname)
     if material.id not in existing_ids:db.add(RecipeItem(product_id=product.id,material_id=material.id,quantity_per_batch=qty,notes='Mínimo previsto na ficha de controle'))
  db.commit()
 finally:db.close()

@app.get('/health')
def health():return {'status':'ok'}
@app.post('/api/auth/login')
def login(data:dict,db:Session=Depends(get_db)):
 u=db.query(User).filter_by(username=data.get('username')).first()
 if not u or not u.active or not pwd.verify(data.get('password',''),u.password_hash):raise HTTPException(401,'Usuário ou senha inválidos')
 tok=jwt.encode({'sub':str(u.id),'exp':datetime.utcnow()+timedelta(hours=12)},SECRET,algorithm='HS256')
 return {'access_token':tok,'token_type':'bearer','must_change_password':u.must_change_password,'user':{'username':u.username,'role':u.role}}
@app.post('/api/auth/change-password')
def change(data:dict,u=Depends(auth),db:Session=Depends(get_db)):
 p=data.get('password','')
 if len(p)<8:raise HTTPException(400,'Use uma senha com pelo menos 8 caracteres')
 u.password_hash=pwd.hash(p);u.must_change_password=False;db.commit();return {'ok':True}
@app.get('/api/me')
def me(u=Depends(auth)):return {'username':u.username,'role':u.role,'must_change_password':u.must_change_password}
@app.get('/api/users')
def users(u=Depends(manager),db:Session=Depends(get_db)):return [{k:v for k,v in item_dict(x).items() if k!='password_hash'} for x in db.query(User).order_by(User.id).all()]
@app.post('/api/users')
def create_user(d:dict,u=Depends(manager),db:Session=Depends(get_db)):
 name=d.get('username','').strip()
 if not name or db.query(User).filter_by(username=name).first():raise HTTPException(400,'Informe um usuário único')
 role=d.get('role','producao')
 if role not in ('gestao','gerente','producao','estoque'):raise HTTPException(400,'Perfil inválido')
 x=User(username=name,password_hash=pwd.hash(d.get('password') or '123456'),role=role);db.add(x);db.flush();log(db,'user',x.id,'criado',u);db.commit();return {'id':x.id,'username':x.username}
@app.post('/api/users/{uid}/reset-password')
def reset(uid:int,u=Depends(manager),db:Session=Depends(get_db)):
 x=db.get(User,uid)
 if not x:raise HTTPException(404,'Usuário não encontrado')
 x.password_hash=pwd.hash('123456');x.must_change_password=True;db.commit();return {'ok':True,'temporary_password':'123456'}

@app.get('/api/{kind}')
def list_items(kind:str,q:str='',start:str|None=None,end:str|None=None,period:str='month',u=Depends(auth),db:Session=Depends(get_db)):
 if kind=='dashboard':return dashboard(start,end,u,db)
 if kind=='reports':return reports(period,start,end,u,db)
 tables={'products':Product,'products-all':Product,'raw-materials':RawMaterial,'suppliers':Supplier,'recipes':RecipeItem,'productions':Production,'entries':StockEntry,'adjustments':StockAdjustment,'vehicles':Vehicle,'dispatches':Dispatch,'dispatch-items':DispatchItem,'audit':AuditLog,'users':User}
 Model=tables.get(kind)
 if not Model:raise HTTPException(404,'Módulo não encontrado')
 if kind=='users':return users(u,db)
 query=db.query(Model)
 if kind in ('products','products-all'):
  query=query.filter(Product.active.is_(True),~func.lower(Product.name).in_([n.lower() for n in LEGACY_PRODUCT_NAMES]))
 if q and hasattr(Model,'name'):query=query.filter(Model.name.ilike(f'%{q}%'))
 return [item_dict(x) for x in query.order_by(Model.id.desc()).limit(300).all()]
@app.post('/api/{kind}')
def create_item(kind:str,d:dict,u=Depends(auth),db:Session=Depends(get_db)):
 if kind=='productions':return production(d,u,db)
 if kind=='entries':return entry(d,u,db)
 if kind=='adjustments':return adjust(d,u,db)
 if kind=='dispatches':return dispatch(d,u,db)
 models={'products':Product,'raw-materials':RawMaterial,'suppliers':Supplier,'recipes':RecipeItem,'vehicles':Vehicle}
 Model=models.get(kind)
 if not Model:raise HTTPException(404,'Use o fluxo específico deste módulo')
 if kind=='recipes' and u.role not in ('admin','gestao','gerente'):raise HTTPException(403,'Apenas gestão pode alterar fórmulas')
 if kind in ('products','raw-materials','suppliers','vehicles') and u.role not in ('admin','gestao','gerente'):raise HTTPException(403,'Apenas gestão pode alterar cadastros')
 allowed={c.name for c in Model.__table__.columns}-{ 'id' }
 x=Model(**{k:v for k,v in d.items() if k in allowed and v is not None});db.add(x);db.flush();log(db,kind,x.id,'criado',u);db.commit();db.refresh(x);return item_dict(x)
@app.put('/api/{kind}/{iid}')
def update_item(kind:str,iid:int,d:dict,u=Depends(manager),db:Session=Depends(get_db)):
 if kind=='productions':return correct_production(iid,d,u,db)
 models={'products':Product,'raw-materials':RawMaterial,'suppliers':Supplier,'vehicles':Vehicle,'recipes':RecipeItem};Model=models.get(kind)
 if not Model:raise HTTPException(404,'Módulo não encontrado')
 x=db.get(Model,iid)
 if not x:raise HTTPException(404,'Registro não encontrado')
 for k,v in d.items():
  if k in Model.__table__.columns.keys() and k!='id':setattr(x,k,v)
 log(db,kind,iid,'alterado',u,d.get('reason'));db.commit();return item_dict(x)
@app.delete('/api/{kind}/{iid}')
def delete_item(kind:str,iid:int,reason:str='',u=Depends(manager),db:Session=Depends(get_db)):
 models={'products':Product,'raw-materials':RawMaterial,'suppliers':Supplier,'vehicles':Vehicle,'recipes':RecipeItem};Model=models.get(kind)
 if not Model:raise HTTPException(404,'Módulo não encontrado')
 x=db.get(Model,iid)
 if not x:raise HTTPException(404,'Registro não encontrado')
 if kind=='products':x.active=False
 else:db.delete(x)
 log(db,kind,iid,'inativado/removido',u,reason);db.commit();return {'ok':True}

@app.post('/api/entries')
def entry(d:dict,u=Depends(auth),db:Session=Depends(get_db)):
 m=db.get(RawMaterial,d.get('material_id'));q=float(d.get('quantity',0))
 if not m or q<=0:raise HTTPException(400,'Insumo e quantidade válida são obrigatórios')
 expiry=d.get('expires_at')
 if expiry:expiry=datetime.fromisoformat(expiry)
 x=StockEntry(material_id=m.id,quantity=q,supplier_id=d.get('supplier_id'),invoice_number=d.get('invoice_number'),lot=d.get('lot'),expires_at=expiry,created_by=u.username,notes=d.get('notes'));m.current_stock+=q;db.add(x);db.flush();log(db,'entry',x.id,'entrada NF',u);db.commit();return item_dict(x)
@app.post('/api/adjustments')
def adjust(d:dict,u=Depends(auth),db:Session=Depends(get_db)):
 q=float(d.get('quantity',0));reason=d.get('reason','perda');notes=d.get('notes','').strip()
 if q<=0 or not notes:raise HTTPException(400,'Quantidade e motivo detalhado são obrigatórios')
 if d.get('material_id'):
  x=db.get(RawMaterial,d['material_id']);col='current_stock'
 elif d.get('product_id'):
  x=db.get(Product,d['product_id']);col='stock'
 else:x=None
 if not x:raise HTTPException(400,'Selecione um insumo ou produto')
 if reason!='devolucao' and getattr(x,col)<q:raise HTTPException(409,'Ajuste maior que o estoque disponível')
 setattr(x,col,getattr(x,col)+q if reason=='devolucao' else getattr(x,col)-q);a=StockAdjustment(material_id=d.get('material_id'),product_id=d.get('product_id'),quantity=q,reason=reason,notes=notes,created_by=u.username);db.add(a);db.flush();log(db,'adjustment',a.id,'devolução' if reason=='devolucao' else 'perda/avaria',u,notes);db.commit();return {'ok':True}
@app.post('/api/productions')
def production(d:dict,u=Depends(auth),db:Session=Depends(get_db)):
 p=db.get(Product,d.get('product_id'));qty=int(d.get('quantity',0))
 if not p or qty<1:raise HTTPException(400,'Produto e quantidade válida são obrigatórios')
 recipes=db.query(RecipeItem).filter_by(product_id=p.id).all()
 if not recipes:raise HTTPException(409,'Este produto ainda não possui fórmula cadastrada. Cadastre a fórmula antes de registrar a batelada.')
 # A fórmula operacional é preenchida na própria batelada. O cadastro de
 # RecipeItem é opcional e serve apenas para sugerência/parametrização futura.
 factor=1
 needs={}
 for r in recipes:needs[r.material_id]=needs.get(r.material_id,0)+r.quantity_per_batch*factor
 actual_by_name={'areia':d.get('sand_kg'),'cimento':d.get('cement_kg'),'cimento branco':d.get('cement_kg'),'cimento cinza':d.get('cement_kg'),'celulose':d.get('cellulose_kg'),'resina':d.get('resin_kg'),'cal hidratado':d.get('hydrated_lime_kg'),'filler':d.get('filler_kg'),'pigmento':d.get('pigment_kg')}
 # Todo insumo pode ser informado diretamente pelo id. Isso contempla
 # embalagens, fita para palete e novos insumos cadastrados pela empresa.
 for r in recipes:
  value=d.get(f'input_{r.material_id}')
  if value is not None and value!='':actual_by_name[f'__id_{r.material_id}']=float(value)
 actual_needs={}
 for material in db.query(RawMaterial).filter(RawMaterial.category.in_(['embalagem','material auxiliar'])).all():
  value=d.get(f'input_{material.id}')
  if value not in (None,'') and float(value)>0:needs[material.id]=float(value)
 for material in db.query(RawMaterial).all():
  value=d.get(f'input_{material.id}')
  if material.id not in needs and value not in (None,'') and float(value)>0:needs[material.id]=float(value)
 below=[]
 for mid,minimum in needs.items():
  material=db.get(RawMaterial,mid);actual_value=actual_by_name.get(f'__id_{mid}',actual_by_name.get(material.name.lower()))
  actual_needs[mid]=float(actual_value) if actual_value is not None else minimum
  if actual_value is not None and float(actual_value)<minimum:below.append(f'{material.name}: mínimo {minimum:g} kg, informado {float(actual_value):g} kg')
 if below:raise HTTPException(409,'Insumo abaixo do mínimo da fórmula: '+'; '.join(below))
 for mid,need in actual_needs.items():
  m=db.get(RawMaterial,mid)
  if not m or m.current_stock<need:raise HTTPException(409,f'Estoque insuficiente de {m.name if m else "insumo"}: necessário {need:g}, disponível {m.current_stock if m else 0:g} {m.unit if m else ""}')
 for mid,need in actual_needs.items():db.get(RawMaterial,mid).current_stock-=need
 p.stock+=qty;today=local_now().date().strftime('%Y%m%d');n=db.query(Production).filter(func.date(Production.produced_at)==local_now().date()).count()+1
 actual_value=d.get('actual_weight_kg')
 actual=float(actual_value) if actual_value not in (None,'') else None
 margin=float(d.get('safety_margin_kg') or 0)
 if margin<0:raise HTTPException(400,'A margem de segurança não pode ser negativa')
 x=Production(product_id=p.id,batch_code=f'{today}-{n:03}',quantity=qty,operator=d.get('operator'),shift=d.get('shift'),brand_lot=d.get('brand_lot'),sand_kg=d.get('sand_kg') or 0,cement_kg=d.get('cement_kg') or 0,additive_kg=d.get('additive_kg') or 0,additive_r_kg=d.get('additive_r_kg') or 0,additive_c_kg=d.get('additive_c_kg') or 0,cellulose_kg=d.get('cellulose_kg') or 0,resin_kg=d.get('resin_kg') or 0,hydrated_lime_kg=d.get('hydrated_lime_kg') or 0,filler_kg=d.get('filler_kg') or 0,pigment_kg=d.get('pigment_kg') or 0,cement_brand=d.get('cement_brand'),production_hour=d.get('production_hour'),raw_lot=d.get('raw_lot'),loss_kg=d.get('loss_kg') or 0,safety_margin_kg=margin,actual_weight_kg=actual,observation=d.get('observation'),created_by=u.username);db.add(x);db.flush()
 for mid,need in actual_needs.items():db.add(ProductionConsumption(production_id=x.id,material_id=mid,quantity=need))
 log(db,'production',x.id,'produção registrada',u);db.commit();result=item_dict(x);result['weight_alert']=bool(actual is not None and float(actual)<20);return result
@app.post('/api/productions/{pid}/cancel')
def cancel_production(pid:int,d:dict,u=Depends(auth),db:Session=Depends(get_db)):
 x=db.get(Production,pid);reason=d.get('reason','').strip()
 if not x:raise HTTPException(404,'Produção não encontrada')
 if not reason:raise HTTPException(400,'Informe o motivo do cancelamento')
 if x.status=='cancelada':raise HTTPException(409,'Produção já cancelada')
 p=db.get(Product,x.product_id)
 if p.stock<x.quantity:raise HTTPException(409,'Estoque de produto insuficiente para estornar esta produção')
 snapshots=db.query(ProductionConsumption).filter_by(production_id=x.id).all()
 for snap in snapshots:db.get(RawMaterial,snap.material_id).current_stock+=snap.quantity
 p.stock-=x.quantity;x.status='cancelada';x.canceled_reason=reason;log(db,'production',pid,'cancelada',u,reason);db.commit();return {'ok':True}
def correct_production(pid:int,d:dict,u,db:Session):
 x=db.get(Production,pid);reason=d.get('reason','').strip()
 if not x:raise HTTPException(404,'Produção não encontrada')
 if not reason:raise HTTPException(400,'Informe o motivo da correção')
 if x.status!='concluida':raise HTTPException(409,'Só é possível corrigir produção concluída')
 p=db.get(Product,x.product_id);new_product=db.get(Product,d.get('product_id',x.product_id));new_qty=int(d.get('quantity',x.quantity))
 if not new_product or new_qty<1:raise HTTPException(400,'Produto e quantidade inválidos')
 if p.stock<x.quantity:raise HTTPException(409,'Estoque atual não permite estornar a produção anterior')
 for snap in db.query(ProductionConsumption).filter_by(production_id=x.id):db.get(RawMaterial,snap.material_id).current_stock+=snap.quantity
 old_stock=p.stock-x.quantity
 new_recipes=db.query(RecipeItem).filter_by(product_id=new_product.id).all()
 if not new_recipes:raise HTTPException(409,'Cadastre a fórmula do novo produto antes de corrigir')
 needs={}
 for r in new_recipes:needs[r.material_id]=needs.get(r.material_id,0)+r.quantity_per_batch*new_qty/100
 for mid,need in needs.items():
  m=db.get(RawMaterial,mid)
  if m.current_stock<need:raise HTTPException(409,f'Estoque insuficiente de {m.name}')
 for snap in db.query(ProductionConsumption).filter_by(production_id=x.id):db.delete(snap)
 for mid,need in needs.items():
  db.get(RawMaterial,mid).current_stock-=need
  db.add(ProductionConsumption(production_id=x.id,material_id=mid,quantity=need))
 p.stock=old_stock
 if new_product.id!=p.id:new_product.stock+=new_qty
 else:p.stock+=new_qty
 for k in ('operator','shift','brand_lot','sand_kg','cement_kg','additive_kg','loss_kg','safety_margin_kg','actual_weight_kg','observation'):
  if k in d:setattr(x,k,d[k])
 x.product_id=new_product.id;x.quantity=new_qty
 log(db,'production',pid,'corrigida',u,reason);db.commit();return item_dict(x)
@app.post('/api/dispatches')
def dispatch(d:dict,u=Depends(auth),db:Session=Depends(get_db)):
 rows=d.get('items') or []
 if not d.get('customer') or not rows:raise HTTPException(400,'Cliente e pelo menos um produto são obrigatórios')
 for row in rows:
  p=db.get(Product,row.get('product_id'));q=int(row.get('quantity',0))
  if not p or q<1 or p.stock<q:raise HTTPException(409,f'Estoque insuficiente para {p.name if p else "produto"}')
 num=f'ROM-{local_now():%Y%m%d}-{db.query(Dispatch).count()+1:04}'
 x=Dispatch(number=num,customer=d['customer'],vehicle_id=d.get('vehicle_id'),driver=d.get('driver'),created_by=u.username,notes=d.get('notes'),stock_deducted=False);db.add(x);db.flush()
 for row in rows:
  p=db.get(Product,row['product_id']);q=int(row['quantity']);db.add(DispatchItem(dispatch_id=x.id,product_id=p.id,quantity=q))
 log(db,'dispatch',x.id,'romaneio criado',u);db.commit();return {'id':x.id,'number':num,'status':x.status}
@app.post('/api/dispatches/{did}/status')
def dispatch_status(did:int,d:dict,u=Depends(auth),db:Session=Depends(get_db)):
 x=db.get(Dispatch,did);status=d.get('status')
 if not x:raise HTTPException(404,'Romaneio não encontrado')
 if x.status in ('finalizada','cancelada'):raise HTTPException(409,'Romaneio já encerrado')
 if status not in ('solicitada','separada','carregada','finalizada','cancelada'):raise HTTPException(400,'Etapa inválida')
 if status=='finalizada' and not d.get('checked_by'):raise HTTPException(400,'Informe o empilhador que conferiu')
 if status in ('carregada','finalizada') and not x.stock_deducted:
  items=db.query(DispatchItem).filter_by(dispatch_id=did).all()
  for row in items:
   product=db.get(Product,row.product_id)
   if not product or product.stock<row.quantity:raise HTTPException(409,f'Estoque insuficiente para {product.name if product else "produto"}')
  for row in items:db.get(Product,row.product_id).stock-=row.quantity
  x.stock_deducted=True
 if status=='cancelada':
  reason=d.get('reason','').strip()
  if not reason:raise HTTPException(400,'Informe o motivo do cancelamento')
  if x.stock_deducted:
   for row in db.query(DispatchItem).filter_by(dispatch_id=did):db.get(Product,row.product_id).stock+=row.quantity
   x.stock_deducted=False
  log(db,'dispatch',did,'cancelado',u,reason)
 x.status=status;x.checked_by=d.get('checked_by',x.checked_by);db.commit();return {'ok':True}
@app.get('/api/dashboard')
def dashboard(start:str|None=None,end:str|None=None,u=Depends(auth),db:Session=Depends(get_db)):
 s=date.fromisoformat(start) if start else local_now().date();e=date.fromisoformat(end) if end else s
 prods=db.query(Production).filter(func.date(Production.produced_at)>=s,func.date(Production.produced_at)<=e,Production.status=='concluida').all()
 return {'production':sum(x.quantity for x in prods),'batches':len(prods),'products':db.query(Product).filter(Product.active.is_(True)).count(),'materials':db.query(RawMaterial).count(),'material_alerts':db.query(RawMaterial).filter(RawMaterial.minimum_stock>0,RawMaterial.current_stock<=RawMaterial.minimum_stock).count(),'product_alerts':db.query(Product).filter(Product.minimum_stock>0,Product.stock<=Product.minimum_stock,Product.active.is_(True)).count(),'material_stock':[{'name':m.name,'stock':m.current_stock,'unit':m.unit,'minimum':m.minimum_stock} for m in db.query(RawMaterial).order_by(RawMaterial.name)],'product_stock':[{'name':p.name,'stock':p.stock,'unit':p.unit,'minimum':p.minimum_stock} for p in db.query(Product).filter(Product.active.is_(True)).order_by(Product.name)],'recent_productions':[item_dict(x) for x in db.query(Production).order_by(Production.id.desc()).limit(8)],'alerts':[{'type':'matéria-prima','name':m.name,'stock':m.current_stock,'unit':m.unit,'minimum':m.minimum_stock} for m in db.query(RawMaterial).filter(RawMaterial.minimum_stock>0,RawMaterial.current_stock<=RawMaterial.minimum_stock).all()]+[{'type':'produto acabado','name':p.name,'stock':p.stock,'unit':p.unit,'minimum':p.minimum_stock} for p in db.query(Product).filter(Product.minimum_stock>0,Product.stock<=Product.minimum_stock,Product.active.is_(True)).all()]}
@app.get('/api/reports')
def reports(period:str='month',start:str|None=None,end:str|None=None,u=Depends(auth),db:Session=Depends(get_db)):
 now=local_now().date();s=date.fromisoformat(start) if start else (now if period=='day' else now-timedelta(days=6) if period=='week' else now.replace(day=1) if period=='month' else now.replace(month=1,day=1));e=date.fromisoformat(end) if end else now
 ps=db.query(Production).filter(func.date(Production.produced_at)>=s,func.date(Production.produced_at)<=e,Production.status=='concluida').all()
 grouped={}
 for p in ps:grouped[p.product_id]=grouped.get(p.product_id,0)+p.quantity
 return {'start':str(s),'end':str(e),'total':sum(p.quantity for p in ps),'by_product':[{'product':db.get(Product,k).name,'quantity':v} for k,v in grouped.items()],'productions':[item_dict(p) for p in ps]}
