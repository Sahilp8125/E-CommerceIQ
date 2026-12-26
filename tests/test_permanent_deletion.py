from sqlalchemy import select

from app.extensions import db
from app.models import Access, Audit, Category, Company, Product, Sale, User
from conftest import login
import pytest
from test_commerceiq import import_csv


def test_product_links_and_company_deletion(app, client):
    assert login(client).status_code == 302
    assert client.post('/records/sales/new', data=dict(company_id=1, order_id='D1',
        order_date='2026-01-01', product_id='P1', product_name='Linked', category='Office',
        quantity=1, sales=50)).status_code == 302
    with app.app_context():
        product = db.session.scalar(select(Product.id).where(Product.company_id == 1))
        category = db.session.scalar(select(Category.id).where(Category.company_id == 1))
    assert client.post(f'/delete/product/{product}').status_code == 409
    assert client.post(f'/delete/category/{category}').status_code == 409
    assert client.post('/delete/company/1', data={'confirmation':'wrong'}).status_code == 400
    assert client.post('/delete/company/1', data={'confirmation':'ALPHA'}).status_code == 302
    with app.app_context():
        assert db.session.get(Company, 1) is None
        assert db.session.scalar(select(Sale.id).where(Sale.company_id == 1)) is None
        assert db.session.get(Product, product) is None
        assert db.session.get(User, 3) is not None
        assert db.session.scalar(select(Access.user_id).where(Access.company_id == 1)) is None
        assert db.session.scalar(select(Audit.id).where(Audit.action == 'Permanently deleted company'))


def test_user_and_unlinked_product_deletion(app, client):
    assert login(client).status_code == 302
    assert client.post('/delete/user/1').status_code == 400
    assert client.post('/delete/user/3').status_code == 302
    assert client.post('/records/products/new', data=dict(company_id=1, product_id='UNUSED',
        product_name='Unused', category='Unused category')).status_code == 302
    with app.app_context():
        ident = db.session.scalar(select(Product.id))
        category = db.session.scalar(select(Category.id))
    assert client.post(f'/delete/product/{ident}').status_code == 302
    assert client.post(f'/delete/category/{category}').status_code == 302
    with app.app_context():
        assert db.session.get(User, 3) is None
        assert db.session.get(Product, ident) is None


def test_deletion_permissions_and_pages(app, client):
    assert login(client, 'manager').status_code == 302
    assert client.post('/delete/company/1', data={'confirmation':'ALPHA'}).status_code == 403
    with app.app_context():
        product = Product(company_id=2,code='OTHER',name='Other company')
        db.session.add(product)
        db.session.commit()
        ident=product.id
    assert client.post(f'/delete/product/{ident}').status_code == 403
    assert client.get('/records/categories').status_code == 200
    assert client.get('/admin/users/3/edit').status_code == 200
    viewer = app.test_client()
    assert login(viewer,'viewer').status_code == 302
    assert viewer.post(f'/delete/product/{ident}').status_code == 403


def test_deleting_batch_preserves_business_rows(app, client):
    from app.models import Batch, ImportErrorRow
    assert login(client).status_code == 302
    assert import_csv(client).status_code == 302
    with app.app_context():
        batch = db.session.scalar(select(Batch.id))
        original_count = db.session.scalar(select(db.func.count(Sale.id)))
    assert client.get(f'/data/imports/{batch}').status_code == 200
    assert client.post(f'/delete/batch/{batch}').status_code == 302
    with app.app_context():
        assert db.session.get(Batch, batch) is None
        assert db.session.scalar(select(db.func.count(Sale.id))) == original_count
        assert db.session.scalar(select(Sale.id).where(Sale.batch_id.is_not(None))) is None


@pytest.mark.parametrize('role', ['manager', 'analyst', 'viewer'])
def test_only_super_admin_can_permanently_delete(client, role):
    assert login(client, role).status_code == 302
    for route in ['/delete/company/1', '/delete/user/3', '/delete/product/1',
                  '/delete/category/1', '/delete/subcategory/1', '/delete/batch/1',
                  '/records/sales/1/delete', '/records/purchases/1/delete',
                  '/records/returns/1/delete', '/records/inventory/1/delete',
                  '/records/sales/bulk-delete']:
        assert client.post(route).status_code == 403, route
    if role == 'manager':
        for route in ['/records/products', '/records/sales', '/records/categories', '/admin/users/3/edit']:
            response = client.get(route)
            assert response.status_code == 200
            assert b'Permanently delete' not in response.data
