"""service_catalog-owned customer HTTP handlers; no duplicate route implementations."""
from fastapi import APIRouter, Request, Depends
from foundation.database.dependencies import db_session
from modules.authorization.public import actor
from modules.service_catalog.public import CATALOG
from modules.object_storage.application.service import enabled
from modules.invoices.application.wallet_views import monetary_rates

router=APIRouter(prefix='/api/console/v1',tags=['customer'])

@router.get('/services')
def services(request:Request,db=Depends(db_session)):
    actor(request,db);settings=request.app.state.settings;return {'items':CATALOG+[{'id':'object-storage','name':'Object Storage','status':'available' if enabled(settings) else 'roadmap','description':'Independent persistent S3-compatible buckets with direct provider connectivity.','operations':['bucket','keys','objects'] if enabled(settings) else []}],'currency':'USD','pricing_approved':settings.pricing_approved,'rates':monetary_rates(settings)}

