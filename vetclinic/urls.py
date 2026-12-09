from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from appointments import views
from clients import views as clients_views
from pharmacy import views as pharmacy_views
from orders import views as orders_views
from users import views as users_views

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
    path('captcha/', include('captcha.urls')),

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

    # История заказов клиента
    path('my-orders/', clients_views.my_orders, name='my_orders'),
    path('my-orders/<int:order_id>/', clients_views.order_detail, name='order_detail'),

    path('orders/', orders_views.pharmacist_orders, name='pharmacist_orders'),
    path('orders/<int:order_id>/', orders_views.pharmacist_order_detail, name='pharmacist_order_detail'),
    path('orders/<int:order_id>/status/', orders_views.pharmacist_order_status, name='pharmacist_order_status'),
    
    path('inventory/', pharmacy_views.inventory_list, name='pharmacist_inventory'),
    path('inventory/add-new/', pharmacy_views.stock_add_new, name='stock_add_new'),
    path('inventory/<int:inventory_id>/delete/', pharmacy_views.stock_delete, name='stock_delete'),
    path('inventory/<int:inventory_id>/incoming/', pharmacy_views.stock_incoming, name='stock_incoming'),
    path('inventory/<int:inventory_id>/write-off/', pharmacy_views.stock_write_off, name='stock_write_off'),
    path('inventory/write-off-act/<int:writeoff_id>/', pharmacy_views.writeoff_act, name='writeoff_act'),
    
    path('my-appointments/', clients_views.my_appointments, name='my_appointments'),
    path('appointment/<int:appointment_id>/pay/', clients_views.pay_appointment, name='pay_appointment'),

    

     # Уведомления
    path('notifications/', users_views.notifications_list, name='notifications'),
    path('notifications/read-all/', users_views.notifications_read_all, name='notifications_read_all'),

     # ВРАЧЕБНЫЙ БЛОК
    path('doctor/dashboard/', views.doctor_dashboard, name='doctor_dashboard'),
    path('doctor/appointment/<int:appointment_id>/', views.doctor_appointment_detail, name='doctor_appointment_detail'),
    path('review/<int:appointment_id>/', views.review_create, name='review_create'),

    







]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
