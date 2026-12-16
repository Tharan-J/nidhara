import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_colors.dart';
import '../../../app/theme/app_typography.dart';
import '../../../shared/models/live_models.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/providers/live_workflow_providers.dart';
import '../../../shared/widgets/live_state_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';

/// Screen 05 — Business Profile (Profile Page)
/// Uncarded layout placing About, Evidence Readiness, and Consent directly on the plain background with clean dividers,
/// keeping subtle containers only for Key Stats and Business in Evidence photo grid.
class BusinessProfileScreen extends ConsumerStatefulWidget {
  const BusinessProfileScreen({super.key});

  @override
  ConsumerState<BusinessProfileScreen> createState() =>
      _BusinessProfileScreenState();
}

class _BusinessProfileScreenState extends ConsumerState<BusinessProfileScreen> {
  String _businessName = 'Lakshmi Tailoring & Boutique';
  String _ownerName = 'Lakshmi Devi';
  String _category = 'Tailoring';
  String _aboutText =
      'Stitching custom bridal blouses, everyday wear, and school uniforms in Madurai since 2019. Proudly serving 150+ local families with quality craftsmanship.';

  void _showEditProfileDialog() {
    final nameCtrl = TextEditingController(text: _businessName);
    final ownerCtrl = TextEditingController(text: _ownerName);
    final categoryCtrl = TextEditingController(text: _category);
    final aboutCtrl = TextEditingController(text: _aboutText);

    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surfaceCard,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (context) {
        return Padding(
          padding: EdgeInsets.only(
            left: 20,
            right: 20,
            top: 20,
            bottom: MediaQuery.of(context).viewInsets.bottom + 24,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: <Widget>[
                  Text('Edit Business Profile', style: AppTypography.headlineSm),
                  IconButton(
                    onPressed: () => Navigator.pop(context),
                    icon: const Icon(Icons.close_rounded),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              TextField(
                controller: nameCtrl,
                decoration: const InputDecoration(
                  labelText: 'Business Name',
                ),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: ownerCtrl,
                decoration: const InputDecoration(
                  labelText: 'Owner Name',
                ),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: categoryCtrl,
                decoration: const InputDecoration(
                  labelText: 'Category',
                ),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: aboutCtrl,
                maxLines: 3,
                decoration: const InputDecoration(
                  labelText: 'About the Business',
                ),
              ),
              const SizedBox(height: 16),
              SizedBox(
                width: double.infinity,
                height: 48,
                child: ElevatedButton(
                  onPressed: () {
                    setState(() {
                      _businessName = nameCtrl.text.trim();
                      _ownerName = ownerCtrl.text.trim();
                      _category = categoryCtrl.text.trim();
                      _aboutText = aboutCtrl.text.trim();
                    });
                    Navigator.pop(context);
                  },
                  style: ElevatedButton.styleFrom(
                    backgroundColor: AppColors.primaryContainer,
                    shape: const StadiumBorder(),
                  ),
                  child: const Text('Save Changes'),
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  void _showPhotoPickerSheet() {
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: AppColors.surfaceCard,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (context) {
        return Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              Text('Add Evidence Photo', style: AppTypography.headlineSm),
              const SizedBox(height: 6),
              Text(
                'Upload a photo of your shop, tools, or products to strengthen loan readiness.',
                style: AppTypography.bodySm,
              ),
              const SizedBox(height: 16),
              ListTile(
                leading: Container(
                  width: 40,
                  height: 40,
                  decoration: BoxDecoration(
                    color: AppColors.mintSurface,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: const Icon(
                    Icons.photo_camera_rounded,
                    color: AppColors.primaryContainer,
                  ),
                ),
                title: Text('Take Photo (Camera)', style: AppTypography.labelLg),
                subtitle: const Text('Capture new photo with your device camera'),
                onTap: () {
                  Navigator.pop(context);
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(
                      content: Text('Opening Camera... Photo added to evidence grid.'),
                      duration: Duration(seconds: 2),
                    ),
                  );
                },
              ),
              const Divider(color: AppColors.borderCard, height: 1),
              ListTile(
                leading: Container(
                  width: 40,
                  height: 40,
                  decoration: BoxDecoration(
                    color: AppColors.mintSurfaceSubtle,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: const Icon(
                    Icons.photo_library_rounded,
                    color: AppColors.primaryContainer,
                  ),
                ),
                title: Text('Choose from Gallery', style: AppTypography.labelLg),
                subtitle: const Text('Select an existing photo from photo library'),
                onTap: () {
                  Navigator.pop(context);
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(
                      content: Text('Opening Gallery... Photo added to evidence grid.'),
                      duration: Duration(seconds: 2),
                    ),
                  );
                },
              ),
              const SizedBox(height: 12),
            ],
          ),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final isMock = ref.watch(appModeProvider).isMock;
    if (!isMock) {
      return _buildLiveProfile(context);
    }
    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: ListView(
        padding: EdgeInsets.zero,
        children: <Widget>[
          // Header & Cover Stack
          Stack(
            clipBehavior: Clip.none,
            children: <Widget>[
              // Cover Photo
              Container(
                height: 192,
                width: double.infinity,
                decoration: const BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: <Color>[
                      Color(0xFF0F2A5C),
                      Color(0xFF004429),
                    ],
                  ),
                ),
                child: Image.network(
                  'https://lh3.googleusercontent.com/aida-public/AB6AXuDLy-95RkQL2sa6uPtVOQSJaTUHQQOEw6cZ8fBVFd-bQdV4EA8UoKcO8fA9goKGmAlVBJ7-7iosN-fdH3vihh538-I4k-d7yYXgqch466NHl2eXrXb-2nlu0YRaP8uhKrMZyL3htMsoyOCnDoCVN4IJlHBCqdpWHQe9d2Z7g3SEeUDdJ7ENREaD82x3HVCFMoRjhAEuTJ9kgny3af-6hUkAVxCW5xiuMFzurxq_sTs',
                  fit: BoxFit.cover,
                  errorBuilder: (context, error, stackTrace) => Container(
                    color: AppColors.primaryContainer,
                    child: const Icon(
                      Icons.storefront_rounded,
                      size: 64,
                      color: Colors.white24,
                    ),
                  ),
                ),
              ),
              // Soft gradient fade at bottom of cover photo
              Positioned(
                bottom: 0,
                left: 0,
                right: 0,
                height: 64,
                child: Container(
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.topCenter,
                      end: Alignment.bottomCenter,
                      colors: <Color>[
                        Colors.transparent,
                        AppColors.background,
                      ],
                    ),
                  ),
                ),
              ),

              // Floating top action buttons (Help & Settings)
              Positioned(
                top: 16,
                right: 16,
                child: Row(
                  children: <Widget>[
                    GestureDetector(
                      onTap: () {},
                      child: Container(
                        width: 40,
                        height: 40,
                        decoration: BoxDecoration(
                          color: AppColors.surfaceCard.withValues(alpha: 0.85),
                          shape: BoxShape.circle,
                          boxShadow: const <BoxShadow>[
                            BoxShadow(
                              color: Color(0x0C0F2A5C),
                              blurRadius: 8,
                            ),
                          ],
                        ),
                        child: const Icon(
                          Icons.help_outline_rounded,
                          size: 20,
                          color: AppColors.primary,
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    GestureDetector(
                      onTap: () => context.push(AppRoutes.settings),
                      child: Container(
                        width: 40,
                        height: 40,
                        decoration: BoxDecoration(
                          color: AppColors.surfaceCard.withValues(alpha: 0.85),
                          shape: BoxShape.circle,
                          boxShadow: const <BoxShadow>[
                            BoxShadow(
                              color: Color(0x0C0F2A5C),
                              blurRadius: 8,
                            ),
                          ],
                        ),
                        child: const Icon(
                          Icons.settings_outlined,
                          size: 20,
                          color: AppColors.primary,
                        ),
                      ),
                    ),
                  ],
                ),
              ),

              // Overlapping Profile Avatar
              Positioned(
                bottom: -36,
                left: 20,
                child: GestureDetector(
                  onTap: _showEditProfileDialog,
                  child: Container(
                    width: 96,
                    height: 96,
                    padding: const EdgeInsets.all(4),
                    decoration: const BoxDecoration(
                      color: AppColors.surfaceCard,
                      shape: BoxShape.circle,
                      boxShadow: <BoxShadow>[
                        BoxShadow(
                          color: Color(0x1A0F2A5C),
                          blurRadius: 12,
                          offset: Offset(0, 4),
                        ),
                      ],
                    ),
                    child: Stack(
                      children: <Widget>[
                        ClipRRect(
                          borderRadius: BorderRadius.circular(9999),
                          child: Image.network(
                            'https://lh3.googleusercontent.com/aida-public/AB6AXuBk_aX8jmD2oKLTqSUnUNKbXjz5t3JUE7qvFkijWOIQ5_GZI-TnhX-tMFE6GAw0jc8McGKALODeFsvJCEu7VeNCyRgE-K8YtGdYEL87fx4S0AvCTYE6nqcFkTUOK_JmTwG2oW7NXZPtZfrAzt1A170v3SKt4sMszVB3-9l4lUd6Ob2b_3E6UDQYwC9MYdRyCC385A6SvCM1vMGNuk5m6gqC6IQ4k6-HLyAoM-CvFLs',
                            fit: BoxFit.cover,
                            errorBuilder: (context, error, stackTrace) => Container(
                              color: AppColors.mintSurface,
                              child: const Icon(
                                Icons.person_rounded,
                                size: 48,
                                color: AppColors.primaryContainer,
                              ),
                            ),
                          ),
                        ),
                        Positioned(
                          bottom: 0,
                          right: 0,
                          child: Container(
                            padding: const EdgeInsets.all(4),
                            decoration: const BoxDecoration(
                              color: AppColors.primaryContainer,
                              shape: BoxShape.circle,
                            ),
                            child: const Icon(
                              Icons.edit,
                              size: 14,
                              color: Colors.white,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 48),

          // Identity Details
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: <Widget>[
                    Expanded(
                      child: Text(
                        _businessName,
                        style: AppTypography.headlineLg.copyWith(
                          color: AppColors.primary,
                        ),
                      ),
                    ),
                    IconButton(
                      onPressed: _showEditProfileDialog,
                      icon: const Icon(
                        Icons.edit_outlined,
                        size: 20,
                        color: AppColors.primary,
                      ),
                    ),
                  ],
                ),
                Text(_ownerName, style: AppTypography.bodyMd),
                const SizedBox(height: 12),

                // Pill Badges
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: <Widget>[
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 4,
                      ),
                      decoration: BoxDecoration(
                        color: AppColors.mintSurface,
                        borderRadius: BorderRadius.circular(9999),
                      ),
                      child: Text(
                        _category,
                        style: AppTypography.labelMd.copyWith(
                          color: AppColors.primary,
                        ),
                      ),
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 4,
                      ),
                      decoration: BoxDecoration(
                        color: AppColors.mintSurfaceSubtle,
                        border: Border.all(color: AppColors.borderCard),
                        borderRadius: BorderRadius.circular(9999),
                      ),
                      child: Text(
                        'Women-owned',
                        style: AppTypography.labelMd.copyWith(
                          color: AppColors.textPrimary,
                        ),
                      ),
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 4,
                      ),
                      decoration: BoxDecoration(
                        color: AppColors.surfaceContainer,
                        borderRadius: BorderRadius.circular(9999),
                      ),
                      child: Text(
                        'Est. 2019',
                        style: AppTypography.labelMd.copyWith(
                          color: AppColors.textSecondary,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 16),

                // Key Stats (Subtle Container Preserved)
                Container(
                  padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 8),
                  decoration: BoxDecoration(
                    color: AppColors.surfaceCard,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: AppColors.borderCard),
                    boxShadow: const <BoxShadow>[
                      BoxShadow(
                        color: Color(0x0C0F2A5C),
                        blurRadius: 12,
                        offset: Offset(0, 4),
                      ),
                    ],
                  ),
                  child: Row(
                    children: <Widget>[
                      Expanded(
                        child: Column(
                          children: <Widget>[
                            Text(
                              '3 yrs',
                              style: AppTypography.headlineSm.copyWith(
                                color: AppColors.primary,
                              ),
                            ),
                            Text('active', style: AppTypography.bodySm),
                          ],
                        ),
                      ),
                      Container(width: 1, height: 32, color: AppColors.borderCard),
                      Expanded(
                        child: Column(
                          children: <Widget>[
                            Text(
                              '68%',
                              style: AppTypography.headlineSm.copyWith(
                                color: AppColors.primary,
                              ),
                            ),
                            Text('evidence ready', style: AppTypography.bodySm),
                          ],
                        ),
                      ),
                      Container(width: 1, height: 32, color: AppColors.borderCard),
                      Expanded(
                        child: Column(
                          children: <Widget>[
                            Text(
                              '12',
                              style: AppTypography.headlineSm.copyWith(
                                color: AppColors.primary,
                              ),
                            ),
                            Text('documents', style: AppTypography.bodySm),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 24),
                const Divider(color: AppColors.borderCard, height: 1),
                const SizedBox(height: 20),

                // About The Business Section (Uncarded, Directly on Plain Background)
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: <Widget>[
                        Text(
                          'ABOUT THE BUSINESS',
                          style: AppTypography.labelSm.copyWith(
                            color: AppColors.textSecondary,
                            fontWeight: FontWeight.w700,
                            letterSpacing: 0.8,
                          ),
                        ),
                        IconButton(
                          onPressed: _showEditProfileDialog,
                          icon: const Icon(
                            Icons.edit_outlined,
                            size: 18,
                            color: AppColors.textSecondary,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(
                      _aboutText,
                      style: AppTypography.bodyMd.copyWith(height: 1.5),
                    ),
                  ],
                ),
                const SizedBox(height: 24),

                // Business In Evidence (Subtle Container Preserved for Photo Grid)
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: AppColors.surfaceCard,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: AppColors.borderCard),
                    boxShadow: const <BoxShadow>[
                      BoxShadow(
                        color: Color(0x0C0F2A5C),
                        blurRadius: 12,
                        offset: Offset(0, 4),
                      ),
                    ],
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: <Widget>[
                          Text(
                            'BUSINESS IN EVIDENCE',
                            style: AppTypography.labelSm.copyWith(
                              color: AppColors.textSecondary,
                              fontWeight: FontWeight.w700,
                              letterSpacing: 0.8,
                            ),
                          ),
                          Text(
                            '4 photos',
                            style: AppTypography.labelMd.copyWith(
                              color: AppColors.primary,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      GridView.count(
                        shrinkWrap: true,
                        physics: const NeverScrollableScrollPhysics(),
                        crossAxisCount: 3,
                        mainAxisSpacing: 10,
                        crossAxisSpacing: 10,
                        children: <Widget>[
                          _buildEvidenceTile(
                            imageUrl:
                                'https://lh3.googleusercontent.com/aida-public/AB6AXuB5JQuYeFNyzlYApRToemfgQ80WwJ2YULKd8PBPlGg1vsx3WgaXhMqnM35rFY-kP3B0tEWEg32nJqFdqBZUSXhVYi3v4oQKxb4ZQWONE84-xAKrHyxEk_OiGUvLpK1yDpKQA-2PSH2k4LjI0Z6XSeVK2io_b7jCVCdOlnNVl5GW0P_DN3IlG1cjqI5wOds9dAOX4XmpLwBUa0SrZ3dB30szDSD-RUdHDr_vsJHc7K4',
                            label: 'Shop',
                          ),
                          _buildEvidenceTile(
                            imageUrl:
                                'https://lh3.googleusercontent.com/aida-public/AB6AXuDYZZn9XbvF7y17F-Qrefu077YPy3vbin-pynydcfWp0wbSP19wT2fKxvRR7z3P-6orwfo-Ocd4BzJdwwf18TeQDHRZQnucnaAb3haDtnVoqokOdkb7HOXuDMdY_erl05j2l_c--8f9u1t6X990AXjPk6D_fcTIvZx2ITTgMZ74mwfYgvv-FhaQyQUNgWjEDz7MdE9R2b5CAQvgA6F1AokyLHorZIpJdmOar4Rsm0Q',
                            label: 'Machine',
                          ),
                          _buildEvidenceTile(
                            imageUrl:
                                'https://lh3.googleusercontent.com/aida-public/AB6AXuDYj7jRIyWjF2SlyWvYK5Jf9OwNAGq11kodQYPUKHbLirdum9aTuQqCGuFmD0bbYkB880DlzRVt_41lvOMCKT4U_CkgVYoQlCOk6GtG8YlHIKZOksFml5Y6fp0jBFbBmB0P1ps8XGknnToLXfvJVitIdYULjIsXDQR7StVnr90OqtywJnyf62yRHq9XXP6Lgq9BsNBXCxYvxNoz4bIRmREey8pPE5OzbAv2GRIRxKc',
                            label: 'Product',
                          ),
                          _buildEvidenceTile(
                            imageUrl:
                                'https://lh3.googleusercontent.com/aida-public/AB6AXuB_qEmD2icSxOyh64RaMZdspVzMTHkJZNSL-dHLvB_2b0avNPm7yXf9L-a9QQsJi4XyqN8eV5YLggx0ekk5gTizS0paXeyCPcpbcWNE2SU7cgmJy4TJK8ZLKLYuiX646dWsCxohOLFStqEyGOVLyAKPfmWpktVihixP-T_oDS5LOt85C79DLTjp3QrRQmW2Dqa6eBpqZQAXO_tX2SIVh3UgZDrKGEvXi_lSYfNZjrw',
                            label: 'Invoice',
                          ),
                          // Add Photo Tile (Opens Camera/Gallery Sheet)
                          GestureDetector(
                            onTap: _showPhotoPickerSheet,
                            child: Container(
                              decoration: BoxDecoration(
                                color: AppColors.surfaceContainerLow,
                                borderRadius: BorderRadius.circular(12),
                                border: Border.all(
                                  color: AppColors.borderCard,
                                  style: BorderStyle.solid,
                                ),
                              ),
                              child: Column(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: <Widget>[
                                  const Icon(
                                    Icons.add_a_photo_outlined,
                                    size: 24,
                                    color: AppColors.textSecondary,
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    '+ Add photo',
                                    style: AppTypography.labelSm.copyWith(
                                      color: AppColors.textSecondary,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 24),
                const Divider(color: AppColors.borderCard, height: 1),
                const SizedBox(height: 20),

                // Evidence Readiness Section (Uncarded, Directly on Plain Background)
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Text(
                      'EVIDENCE READINESS',
                      style: AppTypography.labelSm.copyWith(
                        color: AppColors.textSecondary,
                        fontWeight: FontWeight.w700,
                        letterSpacing: 0.8,
                      ),
                    ),
                    const SizedBox(height: 12),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: <Widget>[
                        _buildReadinessPill('Revenue history'),
                        _buildReadinessPill('Bank-verified transactions'),
                        _buildReadinessPill('Business documents'),
                        _buildReadinessPill('Receivables tracked'),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Text(
                      'Add 2 more documents to strengthen your profile',
                      style: AppTypography.bodySm,
                    ),
                  ],
                ),
                const SizedBox(height: 24),
                const Divider(color: AppColors.borderCard, height: 1),
                const SizedBox(height: 20),

                // Who Can See Your Profile Section (Uncarded, Directly on Plain Background)
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: <Widget>[
                        Text(
                          'YOU CONTROL WHO SEES THIS',
                          style: AppTypography.labelSm.copyWith(
                            color: AppColors.textSecondary,
                            fontWeight: FontWeight.w700,
                            letterSpacing: 0.8,
                          ),
                        ),
                        const Icon(
                          Icons.verified_user_rounded,
                          size: 20,
                          color: AppColors.primary,
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    RichText(
                      text: TextSpan(
                        style: AppTypography.bodyMd,
                        children: const <TextSpan>[
                          TextSpan(text: 'Shared with: '),
                          TextSpan(
                            text: 'PMEGP scheme application',
                            style: TextStyle(
                              fontWeight: FontWeight.w600,
                              color: AppColors.primary,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 12),
                    OutlinedButton.icon(
                      onPressed: () => context.push(AppRoutes.consent),
                      icon: const Text('Manage sharing'),
                      label: const Icon(Icons.chevron_right_rounded, size: 16),
                      style: OutlinedButton.styleFrom(
                        foregroundColor: AppColors.primary,
                        side: const BorderSide(color: AppColors.primary),
                        shape: const StadiumBorder(),
                        padding: const EdgeInsets.symmetric(
                          horizontal: 16,
                          vertical: 8,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 80),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildEvidenceTile({
    required String imageUrl,
    required String label,
  }) {
    return Stack(
      children: <Widget>[
        ClipRRect(
          borderRadius: BorderRadius.circular(12),
          child: Image.network(
            imageUrl,
            width: double.infinity,
            height: double.infinity,
            fit: BoxFit.cover,
            errorBuilder: (context, error, stackTrace) => Container(
              color: AppColors.surfaceContainer,
              child: const Icon(
                Icons.image_outlined,
                color: AppColors.textSecondary,
              ),
            ),
          ),
        ),
        Positioned(
          bottom: 6,
          left: 6,
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
            decoration: BoxDecoration(
              color: Colors.white.withValues(alpha: 0.90),
              borderRadius: BorderRadius.circular(9999),
            ),
            child: Text(
              label,
              style: AppTypography.labelSm.copyWith(color: AppColors.primary),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildReadinessPill(String label) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
      decoration: BoxDecoration(
        color: AppColors.subtleMintSurface,
        border: Border.all(color: AppColors.onPrimaryContainer),
        borderRadius: BorderRadius.circular(9999),
      ),
      child: Text(
        label,
        style: AppTypography.labelMd.copyWith(color: AppColors.primary),
      ),
    );
  }

  void _showLiveEditDialog(BusinessProfileModel profile) {
    final nameCtrl = TextEditingController(text: profile.name ?? '');
    final ownerCtrl = TextEditingController(text: profile.ownerName ?? '');
    final sectorCtrl = TextEditingController(text: profile.sector ?? '');
    final addressCtrl = TextEditingController(text: profile.address ?? '');
    final panCtrl = TextEditingController(text: profile.panNumber ?? '');

    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surfaceCard,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) {
        return Padding(
          padding: EdgeInsets.only(
            left: 20,
            right: 20,
            top: 20,
            bottom: MediaQuery.of(ctx).viewInsets.bottom + 24,
          ),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text('Edit Business Profile', style: AppTypography.headlineSm),
                const SizedBox(height: 12),
                TextField(controller: ownerCtrl, decoration: const InputDecoration(labelText: 'Owner Name')),
                const SizedBox(height: 10),
                TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Business Name')),
                const SizedBox(height: 10),
                TextField(controller: sectorCtrl, decoration: const InputDecoration(labelText: 'Sector')),
                const SizedBox(height: 10),
                TextField(controller: addressCtrl, decoration: const InputDecoration(labelText: 'Address')),
                const SizedBox(height: 10),
                TextField(controller: panCtrl, decoration: const InputDecoration(labelText: 'PAN Number')),
                const SizedBox(height: 16),
                SizedBox(
                  width: double.infinity,
                  child: ElevatedButton(
                    onPressed: () async {
                      final updates = <String, dynamic>{
                        if (ownerCtrl.text.trim().isNotEmpty) 'owner_name': ownerCtrl.text.trim(),
                        if (nameCtrl.text.trim().isNotEmpty) 'name': nameCtrl.text.trim(),
                        if (sectorCtrl.text.trim().isNotEmpty) 'sector': sectorCtrl.text.trim(),
                        if (addressCtrl.text.trim().isNotEmpty) 'address': addressCtrl.text.trim(),
                        if (panCtrl.text.trim().isNotEmpty) 'pan_number': panCtrl.text.trim(),
                      };
                      await ref.read(businessProfileLiveProvider.notifier).updateProfile(updates);
                      if (ctx.mounted) Navigator.pop(ctx);
                    },
                    child: const Text('Save to Backend'),
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildLiveProfile(BuildContext context) {
    final profileAsync = ref.watch(businessProfileLiveProvider);
    final collAsync = ref.watch(collectionSessionProvider);
    final docsAsync = ref.watch(uploadedDocumentsProvider);

    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 120),
        children: <Widget>[
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: <Widget>[
              Text('Business Profile', style: AppTypography.headlineLg),
              IconButton(
                onPressed: () => context.push(AppRoutes.settings),
                icon: const Icon(Icons.settings_outlined),
              ),
            ],
          ),
          const SizedBox(height: 16),
          profileAsync.when(
            loading: () => const Center(child: CircularProgressIndicator()),
            error: (err, _) => LiveErrorRetryCard(
              message: err.toString(),
              onRetry: () => ref.invalidate(businessProfileLiveProvider),
            ),
            data: (profile) {
              if (profile == null) {
                return Text('No profile found.', style: AppTypography.bodyMd);
              }
              return Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: AppColors.surfaceCard,
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: AppColors.borderCard),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: <Widget>[
                        Expanded(
                          child: Text(
                            profile.name ?? 'Unnamed Business',
                            style: AppTypography.headlineSm,
                          ),
                        ),
                        TextButton.icon(
                          onPressed: () => _showLiveEditDialog(profile),
                          icon: const Icon(Icons.edit_outlined, size: 18),
                          label: const Text('Edit'),
                        ),
                      ],
                    ),
                    Text('Owner: ${profile.ownerName ?? '—'}', style: AppTypography.bodyMd),
                    Text('Sector: ${profile.sector ?? '—'}', style: AppTypography.bodySm),
                    Text('Address: ${profile.address ?? '—'}', style: AppTypography.bodySm),
                    Text('PAN: ${profile.panNumber ?? '—'}', style: AppTypography.bodySm),
                  ],
                ),
              );
            },
          ),
          const SizedBox(height: 16),
          collAsync.when(
            loading: () => const LinearProgressIndicator(),
            error: (err, _) => LiveErrorRetryCard(
              message: err.toString(),
              onRetry: () => ref.invalidate(collectionSessionProvider),
            ),
            data: (coll) {
              if (coll == null) return const SizedBox.shrink();
              return Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: AppColors.surfaceCard,
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: AppColors.borderCard),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Text(
                      'Collection Status: ${coll.status} (${coll.completionPct}%)',
                      style: AppTypography.titleMd,
                    ),
                    if (coll.missingFields.isNotEmpty)
                      Padding(
                        padding: const EdgeInsets.only(top: 6),
                        child: Text(
                          'Missing: ${coll.missingFields.join(', ')}',
                          style: AppTypography.bodySm.copyWith(color: AppColors.badgeAmberText),
                        ),
                      ),
                    if (coll.canComplete) ...<Widget>[
                      const SizedBox(height: 12),
                      ElevatedButton.icon(
                        onPressed: () =>
                            ref.read(collectionSessionProvider.notifier).completeCollection(),
                        icon: const Icon(Icons.play_arrow_rounded),
                        label: const Text('Complete & Process'),
                      ),
                    ],
                  ],
                ),
              );
            },
          ),
          const SizedBox(height: 20),
          Text('Document Vault', style: AppTypography.headlineSm),
          const SizedBox(height: 10),
          docsAsync.when(
            loading: () => const Center(child: CircularProgressIndicator()),
            error: (err, _) => LiveErrorRetryCard(
              message: err.toString(),
              onRetry: () => ref.invalidate(uploadedDocumentsProvider),
            ),
            data: (docs) {
              if (docs.isEmpty) {
                return Text('No documents uploaded yet.', style: AppTypography.bodySm);
              }
              return Column(
                children: docs
                    .map(
                      (d) => Card(
                        margin: const EdgeInsets.only(bottom: 10),
                        child: ListTile(
                          leading: const Icon(Icons.description_outlined),
                          title: Text(d.originalFilename, style: AppTypography.titleMd),
                          subtitle: Text(
                            '${d.classification?.displayLabel ?? 'Unclassified'} · ${d.processingStatus}'
                            '${d.errorMessage != null ? ' · ${d.errorMessage}' : ''}',
                            style: AppTypography.bodySm,
                          ),
                        ),
                      ),
                    )
                    .toList(),
              );
            },
          ),
        ],
      ),
    );
  }
}
