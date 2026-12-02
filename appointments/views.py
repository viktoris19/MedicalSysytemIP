from django.contrib.auth.decorators import login_required 
from django.views.decorators.http import require_POST
from django.shortcuts import render, get_object_or_404, redirect
from django.db.models import Count, Q
from django.urls import reverse_lazy
from django.views.generic import ListView, DetailView, CreateView, UpdateView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied

from .models import Appointment
from .forms import AppointmentFilterForm, AppointmentForm, DocumentForm
from .mixins import DataMixin
from specialists.models import Specialist

class AppointmentListView(LoginRequiredMixin, DataMixin, ListView):
    model = Appointment
    template_name = 'appointments/appointment_list.html'
    context_object_name = 'appointments'
    paginate_by = 5 
    title = 'Записи на прием'
    
    def get_queryset(self):
        queryset = Appointment.objects.active().select_related('patient', 'specialist')
        
        if not self.request.user.is_staff:
            patient = getattr(self.request.user, 'patient', None)
            if patient:
                queryset = queryset.filter(patient=patient)
            else:
                queryset = queryset.none()

        form = AppointmentFilterForm(self.request.GET or None)
        if form.is_bound and form.is_valid():
            if form.cleaned_data.get('date'):
                queryset = queryset.filter(appointment_date=form.cleaned_data['date'])
            if form.cleaned_data.get('specialist'):
                queryset = queryset.filter(specialist=form.cleaned_data['specialist'])
                
        return queryset.order_by('-appointment_date', '-appointment_time')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form'] = AppointmentFilterForm(self.request.GET or None)
        return context


class AppointmentDetailView(LoginRequiredMixin, DataMixin, DetailView):
    model = Appointment
    template_name = 'appointments/appointment_detail.html'
    context_object_name = 'appointment'
    pk_url_kwarg = 'appointment_id'
    title = 'Карточка приема'

    def get_queryset(self):
        queryset = super().get_queryset()
        if not self.request.user.is_staff:
            patient = getattr(self.request.user, 'patient', None)
            if patient:
                return queryset.filter(patient=patient)
            return queryset.none()
        return queryset


class AppointmentCreateView(LoginRequiredMixin, DataMixin, CreateView):
    model = Appointment
    form_class = AppointmentForm
    template_name = 'appointments/appointment_form.html'
    success_url = reverse_lazy('appointments:list')
    title = 'Создание приема'

    def get_initial(self):
        initial = super().get_initial()
        if not self.request.user.is_staff:
            patient = getattr(self.request.user, 'patient', None)
            if patient:
                initial['patient'] = patient
        return initial

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        if not self.request.user.is_staff:
            patient = getattr(self.request.user, 'patient', None)
            if patient:
                form.instance.patient = patient

        specialist = form.cleaned_data['specialist']
        date = form.cleaned_data['appointment_date']
        time = form.cleaned_data['appointment_time']
        
        is_busy = Appointment.objects.active().filter(
            specialist=specialist, appointment_date=date, appointment_time=time
        ).exists()
        
        if is_busy:
            form.add_error(None, "У этого врача уже есть прием на это время.")
            return self.form_invalid(form)
            
        return super().form_valid(form)

class AppointmentUpdateView(LoginRequiredMixin, DataMixin, UpdateView):
    model = Appointment
    form_class = AppointmentForm
    template_name = 'appointments/appointment_form.html'
    success_url = reverse_lazy('appointments:list')
    pk_url_kwarg = 'appointment_id'
    title = 'Редактирование приема'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def get_queryset(self):
        queryset = super().get_queryset()
        if not self.request.user.is_staff:
            patient = getattr(self.request.user, 'patient', None)
            if patient:
                return queryset.filter(patient=patient)
            return queryset.none()
        return queryset

    def form_valid(self, form):
        specialist = form.cleaned_data['specialist']
        date = form.cleaned_data['appointment_date']
        time = form.cleaned_data['appointment_time']

        is_busy = Appointment.objects.active().filter(
            specialist=specialist, appointment_date=date, appointment_time=time
        ).exclude(pk=self.object.pk).exists()
        
        if is_busy:
            form.add_error(None, "У этого врача уже есть прием на это время.")
            return self.form_invalid(form)
            
        return super().form_valid(form)


@login_required
@require_POST
def appointment_cancel(request, appointment_id):
    appointment = get_object_or_404(Appointment, id=appointment_id)

    if not request.user.is_staff:
        patient = getattr(request.user, 'patient', None)
        if not patient or appointment.patient != patient:
            raise PermissionDenied("Вы не можете отменить чужой прием.")

    appointment.status = Appointment.Status.CANCELLED
    appointment.save()
    return redirect('appointments:list')


@login_required
def document_upload(request, appointment_id):
    appointment = get_object_or_404(Appointment, id=appointment_id)

    if not request.user.is_staff:
        patient = getattr(request.user, 'patient', None)
        if not patient or appointment.patient != patient:
            raise PermissionDenied("Вы не можете загружать документы к чужому приему.")

    if request.method == 'POST':
        form = DocumentForm(request.POST, request.FILES)
        if form.is_valid():
            document = form.save(commit=False)
            document.appointment = appointment
            document.save()
            return redirect('appointments:detail', appointment_id=appointment.id)
    else:
        form = DocumentForm()
        
    return render(request, 'appointments/document_form.html', {'form': form, 'appointment': appointment})


@login_required
def statistics(request):
    if not request.user.is_staff:
        raise PermissionDenied("Доступ к статистике разрешен только администраторам.")

    total_stats = Appointment.objects.aggregate(
        total=Count('id'),
        scheduled=Count('id', filter=Q(status=Appointment.Status.SCHEDULED)),
        completed=Count('id', filter=Q(status=Appointment.Status.COMPLETED)),
        cancelled=Count('id', filter=Q(status=Appointment.Status.CANCELLED)),
    )
    by_status = Appointment.objects.values('status').annotate(
        count=Count('id')
    ).order_by('-count')
    status_dict = dict(Appointment.Status.choices)
    for item in by_status:
        item['status'] = status_dict.get(item['status'], item['status'])

    by_specialist = Specialist.objects.annotate(
        appointments_count=Count('appointments')
    ).order_by('-appointments_count')

    context = {
        'total_stats': total_stats,
        'by_status': by_status,
        'by_specialist': by_specialist,
    }
    return render(request, 'appointments/statistics.html', context)