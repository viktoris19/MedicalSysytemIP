from django.views.generic import ListView, DetailView, CreateView, UpdateView
from django.db.models import Q
from django.urls import reverse_lazy
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import PermissionDenied
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from appointments.mixins import DataMixin
from .models import Patient, Profile


class PatientListView(LoginRequiredMixin, UserPassesTestMixin, DataMixin, ListView):
    model = Patient
    template_name = 'patients/patient_list.html'
    context_object_name = 'patients'
    paginate_by = 10  
    title = 'Список пациентов'

    def get_queryset(self):
        queryset = super().get_queryset()
        query = self.request.GET.get('q', '').strip()
        if query:
            queryset = queryset.filter(
                Q(last_name__icontains=query) | Q(first_name__icontains=query)
            )
        return queryset.order_by('last_name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        context['total_count'] = self.get_queryset().count()
        return context

    def test_func(self):
        return self.request.user.is_staff


class PatientDetailView(LoginRequiredMixin, UserPassesTestMixin, DataMixin, DetailView):
    model = Patient
    template_name = 'patients/patient_detail.html'
    context_object_name = 'patient'
    slug_url_kwarg = 'slug'
    title = 'Карточка пациента'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['appointments'] = self.object.appointments.select_related('specialist').order_by('-appointment_date')
        return context

    def test_func(self):
        return self.request.user.is_staff


class RegisterView(CreateView):
    form_class = UserCreationForm
    success_url = reverse_lazy('login')
    template_name = 'registration/register.html'


class ProfileDetailView(LoginRequiredMixin, DetailView):
    model = Profile
    template_name = 'patients/profile_detail.html'
    context_object_name = 'profile'

    def get_object(self, queryset=None):
        return self.request.user.profile


class ProfileUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Profile
    fields = ['avatar', 'phone', 'bio']
    template_name = 'patients/profile_form.html'
    success_url = reverse_lazy('patients:profile')

    def get_object(self, queryset=None):
        return self.request.user.profile

    def test_func(self):
        return self.get_object().user == self.request.user