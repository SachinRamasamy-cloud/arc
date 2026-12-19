"""Public catalog metadata; never exposes unpublished internal configuration."""
from fastapi import APIRouter, Request
from modules.service_catalog.public import CATALOG
from modules.object_storage.application.service import enabled
from modules.invoices.application.wallet_views import monetary_rates
router=APIRouter(prefix='/api/public',tags=['public'])
@router.get('/catalog')
def catalog(request:Request):
    settings=request.app.state.settings
    return {'items':CATALOG+[{'id':'object-storage','name':'Object Storage','status':'available' if enabled(settings) else 'roadmap','description':'Independent persistent S3-compatible buckets.','operations':['bucket','keys','objects'] if enabled(settings) else []}],'currency':'USD','rates':monetary_rates(request.app.state.settings),'pricing_status':'published' if request.app.state.settings.pricing_approved else 'not_published','name':'Arc'}
@router.get('/config')
def config(request:Request):
    settings=request.app.state.settings
    return {'name':'Arc','environment':settings.env,'test_available':True,'live_available':settings.live_enabled,'max_file_bytes':settings.max_file_bytes,'legal_status':'approved' if settings.legal_approved else 'review_required'}
