from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from appointments import views
from clients import views as clients_views
from pharmacy import views as pharmacy_views
from orders import views as orders_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.home, name='home'),
    path('doctors/', views.doctors_list, name='doctors_list'),
    path('add_patient/', views.add_patient, name='add_patient'),

    # О клинике
    path('about/', views.about, name='about'),

    # Добавляем маршрут записи
    path('appointment/<int:doctor_id>/', views.appointment_create, name='appointment_create'),

    # Личный кабинет
    path('profile/', clients_views.profile_view, name='profile'),
    path('profile/edit/', clients_views.edit_profile, name='edit_profile'),
    path('appointment/<int:appointment_id>/cancel/', clients_views.cancel_appointment, name='cancel_appointment'),
    path('accounts/', include('allauth.urls')),
    path('patient/<int:patient_id>/edit/', clients_views.edit_patient, name='edit_patient'),
    path('profile/edit/avatar/', clients_views.edit_avatar, name='edit_avatar'),
    path('appointment/<int:appointment_id>/delete/', views.delete_appointment, name='delete_appointment'),

    # Фармацевт
    path('pharmacy/', pharmacy_views.catalog, name='pharmacy_catalog'),
    path('pharmacy/<int:pk>/', pharmacy_views.drug_detail, name='drug_detail'),

    path('cart/', pharmacy_views.cart_view, name='cart_view'),
    path('cart/add/<int:drug_id>/', pharmacy_views.cart_add, name='cart_add'),
    path('cart/remove/<int:drug_id>/', pharmacy_views.cart_remove, name='cart_remove'),
    path('cart/update/<int:drug_id>/', pharmacy_views.cart_update, name='cart_update'),
    path('cart/update-ajax/<int:drug_id>/', pharmacy_views.cart_update_ajax, name='cart_update_ajax'),
    path('checkout/', pharmacy_views.checkout, name='checkout'),
    path('order-success/<int:order_id>/', pharmacy_views.order_success, name='order_success'),

    path('orders/', orders_views.pharmacist_orders, name='pharmacist_orders'),
    path('inventory/', pharmacy_views.inventory_list, name='pharmacist_inventory'),

    

     # ВРАЧЕБНЫЙ БЛОК
    path('doctor/dashboard/', views.doctor_dashboard, name='doctor_dashboard'),
    path('doctor/appointment/<int:appointment_id>/', views.doctor_appointment_detail, name='doctor_appointment_detail'),







]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)